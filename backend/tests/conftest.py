"""测试公共装配。

必须在 import `app.*` 之前把必填配置写进 os.environ：`app/main.py` 在模块级调用
`load_settings()`，缺键会 SystemExit(1)，测试进程会直接死掉。

配置值全部是假的，不含任何真实密钥（AGENTS.md §1.3）。
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

# ---- 测试环境配置：先于任何 app 导入 ----
# DATABASE_URL 尊重已注入值（CI 的 postgres 服务 / 本机临时库），其余用假值覆盖。
os.environ.update(
    {
        "APP_ENV": "test",
        "APP_VERSION": "0.0.1-test",
        "APP_COMMIT": "testcommit",
        "WEB_PORT": "8080",
        "LOG_LEVEL": "warn",
        "SESSION_SECRET": "t" * 40,
        "DATABASE_URL": os.environ.get(
            "DATABASE_URL", "postgresql+asyncpg://campusclaw:campusclaw@127.0.0.1:5432/campusclaw"
        ),
        "QDRANT_URL": "http://127.0.0.1:6333",
        "LLM_BASE_URL": "http://127.0.0.1:9999",
        "LLM_API_KEY": "test-key-not-a-real-secret",
        "LLM_MODEL": "test-model-v1",
        "EMBEDDING_MODEL": "test-embed-v1",
    }
)


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """进程内调用应用，不起真实端口。"""
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def db_schema() -> AsyncIterator[None]:
    """需要真实表的用例挂这个 fixture：建表 → 用例 → 清表。

    用 create_all/drop_all 而不是 alembic：api-test 门禁跑在 api-migrate 之前，
    CI 的库此时还是空的；迁移本身的正确性由 api-migrate 四步序列单独保证。
    """
    from app.models import Base
    from app.repositories.base import dispose_engine, get_engine

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    # 每个用例一个新事件循环；连接池里的 asyncpg 连接绑旧循环，必须释放
    await dispose_engine()


@pytest.fixture
async def world(db_schema: None) -> AsyncIterator[object]:
    """两班四账号 + 资料/切片 + 智能体/技能的世界种子（tests/support.py）。"""
    from app.repositories.base import session_scope

    from tests.support import seed_world

    async with session_scope() as session:
        seeded = await seed_world(session)
    yield seeded
