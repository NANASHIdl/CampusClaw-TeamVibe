"""当前用户信息接口的未认证用例。

覆盖的 Scenario：
- ID-08 未登录访问当前用户信息：401 + code=1101，data=null，不含任何用户字段
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def test_me_without_cookie_returns_401_envelope(client: AsyncClient) -> None:
    """ID-08：请求不带 Cookie，响应体不得泄露任何用户字段。"""
    response = await client.get("/api/v1/me")

    assert response.status_code == 401
    body = response.json()
    assert body["code"] == 1101
    assert body["data"] is None
    assert len(body["request_id"]) == 26
    assert response.headers["X-Request-ID"] == body["request_id"]
    for field in ("id", "display_name", "role", "classes"):
        assert field not in body
