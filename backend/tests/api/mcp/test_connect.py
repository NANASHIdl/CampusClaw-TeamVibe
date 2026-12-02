"""连接/断开/修改重置：宿主客户端直连进程内 mcp-server（真实 JSON-RPC，不打外网）。

规约依据：mcp-tools/spec.md MC-04 / MC-05 / MC-06
"""

from __future__ import annotations

import pytest
from app.core.config import McpCredential, get_settings
from app.integrations import mcp as mcp_integration
from httpx import URL, AsyncClient
from pydantic import SecretStr

from tests.support import (
    TEST_MCP_TOKEN,
    World,
    login,
    mcp_asgi_client_factory,
)

SERVER_BODY = {
    "name": "campus-tools",
    "base_url": "http://mcp-demo:8090",
    "credential_ref": "campus_demo",
}

SKILL_SOURCE = (
    "名称：工具引导\n"
    "适用条件：去括号,方程\n"
    "工具：formula_hint@campus-tools\n"
    "启用：是\n"
    "\n"
    "先看懂学生卡在哪一步，只给下一步提示。"
)


@pytest.fixture(autouse=True)
def credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        get_settings(),
        "MCP_CREDENTIALS_JSON",
        {
            "campus_demo": McpCredential(
                base_url=SERVER_BODY["base_url"], token=SecretStr(TEST_MCP_TOKEN)
            ),
            "wrong_token": McpCredential(
                base_url=SERVER_BODY["base_url"], token=SecretStr("wrong-token")
            ),
        },
    )


@pytest.fixture
def wired_mcp(monkeypatch: pytest.MonkeyPatch) -> None:
    """宿主 httpx 流量 → 进程内 mcp-server 应用；令牌是测试假值。"""
    monkeypatch.setenv("MCP_AUTH_TOKEN", TEST_MCP_TOKEN)
    monkeypatch.setattr(get_settings(), "ALLOWED_OUTBOUND_HOSTS", "mcp-demo")

    async def resolve_demo(endpoint: URL) -> str:
        assert endpoint.host == "mcp-demo"
        return "192.0.2.1"

    monkeypatch.setattr(mcp_integration, "_resolve_target", resolve_demo)
    monkeypatch.setattr(mcp_integration, "_make_client", mcp_asgi_client_factory())


async def _register(client: AsyncClient, body: dict[str, str] | None = None) -> str:
    response = await client.post("/api/v1/mcp/servers", json=body or SERVER_BODY)
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


async def test_mc04_connect_twice_replaces_catalog(
    client: AsyncClient, world: World, wired_mcp: None
) -> None:
    await login(client, "teacher-a@campus.test")
    server_id = await _register(client)
    for _ in range(2):
        response = await client.post(f"/api/v1/mcp/servers/{server_id}/connect")
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["connected"] is True
        assert data["tool_count"] == 2
        assert data["last_error"] is None

        tools = await client.get(f"/api/v1/mcp/servers/{server_id}/tools")
        items = tools.json()["data"]
        assert {item["name"] for item in items} == {"formula_hint", "unit_convert"}
        for item in items:
            assert item["description"]
            assert item["input_schema"]["type"] == "object"


async def test_mc05_wrong_token_stays_disconnected(
    client: AsyncClient, world: World, wired_mcp: None
) -> None:
    await login(client, "teacher-a@campus.test")
    server_id = await _register(client, {**SERVER_BODY, "credential_ref": "wrong_token"})
    response = await client.post(f"/api/v1/mcp/servers/{server_id}/connect")
    assert response.status_code == 502
    body = response.json()
    assert body["code"] == 1504
    assert body["message"] == "无法连接 MCP 服务器，请检查地址与令牌"

    detail = (await client.get(f"/api/v1/mcp/servers/{server_id}")).json()["data"]
    assert detail["connected"] is False
    assert detail["tool_count"] == 0
    assert "鉴权失败" in detail["last_error"]
    assert TEST_MCP_TOKEN not in detail["last_error"]


async def test_mc05_unreachable_host_stays_disconnected(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    # 127.0.0.1:1 无监听：真实连接失败路径（不出本机）
    server_id = await _register(
        client, {**SERVER_BODY, "base_url": "http://127.0.0.1:1", "credential_ref": ""}
    )
    response = await client.post(f"/api/v1/mcp/servers/{server_id}/connect")
    assert response.status_code == 502
    assert response.json()["code"] == 1504
    detail = (await client.get(f"/api/v1/mcp/servers/{server_id}")).json()["data"]
    assert detail["connected"] is False
    assert detail["last_error"]


async def test_mc06_disconnect_clears_and_blocks_skill_save(
    client: AsyncClient, world: World, wired_mcp: None
) -> None:
    await login(client, "teacher-a@campus.test")
    server_id = await _register(client)
    await client.post(f"/api/v1/mcp/servers/{server_id}/connect")
    created = await client.post("/api/v1/skills", json={"source": SKILL_SOURCE})
    assert created.status_code == 201, created.text
    skill_id = created.json()["data"]["id"]

    for _ in range(2):  # 重复断开幂等
        response = await client.post(f"/api/v1/mcp/servers/{server_id}/disconnect")
        assert response.status_code == 200
        assert response.json()["data"]["connected"] is False
    tools = await client.get(f"/api/v1/mcp/servers/{server_id}/tools")
    assert tools.json()["data"] == []

    saved = await client.put(f"/api/v1/skills/{skill_id}", json={"source": SKILL_SOURCE})
    assert saved.status_code == 400
    assert saved.json()["code"] == 1001


async def test_update_endpoint_resets_connection(
    client: AsyncClient, world: World, wired_mcp: None
) -> None:
    await login(client, "teacher-a@campus.test")
    server_id = await _register(client)
    await client.post(f"/api/v1/mcp/servers/{server_id}/connect")

    renamed = await client.put(
        f"/api/v1/mcp/servers/{server_id}", json={**SERVER_BODY, "name": "campus-tools-2"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["data"]["connected"] is True  # 只改名不重置

    changed = await client.put(
        f"/api/v1/mcp/servers/{server_id}",
        json={
            **SERVER_BODY,
            "name": "campus-tools-2",
            "base_url": "http://other-host:8090",
            "credential_ref": "",
        },
    )
    assert changed.status_code == 200
    data = changed.json()["data"]
    assert data["connected"] is False
    assert data["tool_count"] == 0


async def test_delete_keeps_audit_trail_placeholder(
    client: AsyncClient, world: World, wired_mcp: None
) -> None:
    """删除后详情/工具按不存在处理；调用记录保留由第 6 组审计用例覆盖。"""
    await login(client, "teacher-a@campus.test")
    server_id = await _register(client)
    await client.post(f"/api/v1/mcp/servers/{server_id}/connect")
    response = await client.delete(f"/api/v1/mcp/servers/{server_id}")
    assert response.status_code == 200
    assert response.json()["data"] == {"id": server_id}
    assert (await client.get(f"/api/v1/mcp/servers/{server_id}")).status_code == 404
    assert (await client.get(f"/api/v1/mcp/servers/{server_id}/tools")).status_code == 404
