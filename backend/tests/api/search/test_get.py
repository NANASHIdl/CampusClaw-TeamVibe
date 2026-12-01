"""检索接口的未认证用例。

覆盖的 Scenario：
- RT-12 未登录检索：401 + code=1101，不返回任何命中
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def test_search_without_cookie_returns_401_no_hits(client: AsyncClient) -> None:
    """RT-12：请求不带 Cookie，不得返回命中，也不得退化成空结果冒充成功。"""
    response = await client.get("/api/v1/search", params={"q": "递归树"})

    assert response.status_code == 401
    body = response.json()
    assert body["code"] == 1101
    assert body["data"] is None
    assert len(body["request_id"]) == 26
    assert response.headers["X-Request-ID"] == body["request_id"]
