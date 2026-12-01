"""提问与会话接口用例（业务实现尚未落地，仍是空壳）。

覆盖的 Scenario：
- PC-15 骨架期业务路由返回 501 + code=1500 + message="未实现"（前置条件：带有效会话）
- 未登录访问受保护接口返回 401 + code=1101（docs/specs/03 §1 默认拒绝）
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from app.core.deps import get_current_user
from app.services.auth import Principal
from fastapi import Request
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def authed_client(client: AsyncClient) -> AsyncIterator[AsyncClient]:
    """PC-15 的前置条件是「带有效会话」：用替身满足会话解析，不依赖真实数据库。"""
    from app.main import app

    principal = Principal(
        user_id="01HQ7Z3K9V2M4T8R6B1C0X5DNP",
        display_name="测试教师",
        class_id="01HQ7Z3K9V2M4T8R6B1C0X5DNQ",
        role="teacher",
        classes=(("01HQ7Z3K9V2M4T8R6B1C0X5DNQ", "测试班", "teacher"),),
    )

    async def _resolve(request: Request) -> Principal:
        request.state.user_id = principal.user_id
        request.state.class_id = principal.class_id
        return principal

    app.dependency_overrides[get_current_user] = _resolve
    yield client
    app.dependency_overrides.pop(get_current_user, None)


async def test_sessions_stub_returns_501_with_valid_session(authed_client: AsyncClient) -> None:
    """PC-15：未实现的能力返回 501 而不是 404，避免被误认为路由没挂上。"""
    response = await authed_client.get("/api/v1/sessions")

    assert response.status_code == 501
    body = response.json()
    assert body["code"] == 1500
    assert body["message"] == "未实现"
    assert body["data"] is None
    assert len(body["request_id"]) == 26
    assert response.headers["X-Request-ID"] == body["request_id"]


async def test_sessions_without_cookie_returns_401(client: AsyncClient) -> None:
    """03 §1：空壳路由同样先拒绝未认证请求，准入判定先于能力判定。"""
    response = await client.get("/api/v1/sessions")

    assert response.status_code == 401
    body = response.json()
    assert body["code"] == 1101
    assert body["data"] is None
