"""测试公共装配。

必须在 import `app.*` 之前把必填配置写进 os.environ：`app/main.py` 在模块级调用
`load_settings()`，缺键会 SystemExit(1)，测试进程会直接死掉。

配置值全部是假的，不含任何真实密钥（AGENTS.md §1.3）。
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")


def _validate_test_database_url(raw_url: str) -> str:
    if not raw_url:
        raise pytest.UsageError("请设置 TEST_DATABASE_URL 指向专用 campusclaw_test 数据库")
    url = make_url(raw_url)
    if url.drivername != "postgresql+asyncpg" or url.database != "campusclaw_test":
        raise pytest.UsageError("TEST_DATABASE_URL 必须指向专用 PostgreSQL campusclaw_test 数据库")
    return raw_url


# ---- 测试环境配置：先于任何 app 导入 ----
# 应用配置只可指向测试库；未配置时，纯单元测试使用无服务占位地址。
os.environ.update(
    {
        "APP_ENV": "test",
        "APP_VERSION": "0.0.1-test",
        "APP_COMMIT": "testcommit",
        "WEB_PORT": "8080",
        "LOG_LEVEL": "warn",
        "SESSION_SECRET": "t" * 40,
        "DATABASE_URL": (
            _validate_test_database_url(TEST_DATABASE_URL)
            if TEST_DATABASE_URL
            else "postgresql+asyncpg://test@localhost:1/campusclaw_test"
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
async def db_schema(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    """每例使用独立 schema，任何 DDL 前校验专用测试库。"""
    from app.models import Base
    from app.repositories import base

    url = _validate_test_database_url(TEST_DATABASE_URL)
    schema = f"test_{uuid4().hex}"
    engine = create_async_engine(url, connect_args={"server_settings": {"search_path": schema}})
    monkeypatch.setattr(base, "get_engine", lambda: engine)
    base.get_session_factory.cache_clear()
    try:
        async with engine.begin() as conn:
            await conn.execute(CreateSchema(schema))
            await conn.run_sync(Base.metadata.create_all)
        try:
            yield
        finally:
            async with engine.begin() as conn:
                await conn.execute(DropSchema(schema, cascade=True))
    finally:
        base.get_session_factory.cache_clear()
        await engine.dispose()


@pytest.fixture
async def world(db_schema: None) -> AsyncIterator[object]:
    """两班四账号 + 资料/切片 + 智能体/技能的世界种子（tests/support.py）。"""
    from app.repositories.base import session_scope

    from tests.support import seed_world

    async with session_scope() as session:
        seeded = await seed_world(session)
    yield seeded
