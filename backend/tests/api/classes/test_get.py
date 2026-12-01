"""班级列表接口的未认证用例。

覆盖的 Scenario：
- 未登录访问受保护接口返回 401 + code=1101（docs/specs/03 §1 默认拒绝、02 §3 错误码表）
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def test_list_classes_without_cookie_returns_401(client: AsyncClient) -> None:
    """03 §1：不带 Cookie 的请求在准入层被拒，不暴露任何班级。"""
    response = await client.get("/api/v1/classes")

    assert response.status_code == 401
    body = response.json()
    assert body["code"] == 1101
    assert body["data"] is None
    assert len(body["request_id"]) == 26
    assert response.headers["X-Request-ID"] == body["request_id"]
