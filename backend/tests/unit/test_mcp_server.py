"""mcp-server 子项目协议测试（MC-16）：进程内 ASGI，不打真实端口。"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from tests.support import TEST_MCP_TOKEN, load_mcp_app


@pytest.fixture
async def mcp_client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    monkeypatch.setenv("MCP_AUTH_TOKEN", TEST_MCP_TOKEN)
    app = load_mcp_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://mcp") as ac:
        yield ac


def _auth(token: str = TEST_MCP_TOKEN) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _rpc(method: str, params: dict[str, object] | None = None) -> dict[str, object]:
    return {"jsonrpc": "2.0", "id": 7, "method": method, "params": params or {}}


async def test_health_needs_no_token(mcp_client: AsyncClient) -> None:
    response = await mcp_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_initialize_negotiates_tools(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post(
        "/mcp",
        headers=_auth(),
        json=_rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}}),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 7
    assert body["result"]["capabilities"] == {"tools": {}}
    assert body["result"]["serverInfo"]["name"] == "campus-mcp-demo"


async def test_tools_list_has_two_tools_with_schema(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post("/mcp", headers=_auth(), json=_rpc("tools/list"))
    tools = response.json()["result"]["tools"]
    names = {tool["name"] for tool in tools}
    assert names == {"formula_hint", "unit_convert"}
    for tool in tools:
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"
        assert tool["inputSchema"]["required"]


@pytest.mark.parametrize("headers", [{}, _auth("wrong-token")])
async def test_bad_or_missing_token_is_rpc_error(
    mcp_client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await mcp_client.post("/mcp", headers=headers, json=_rpc("tools/list"))
    body = response.json()
    assert "error" in body
    assert "鉴权失败" in body["error"]["message"]
    assert "result" not in body


async def test_empty_configured_token_rejects_everything(
    mcp_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MCP_AUTH_TOKEN", "")
    response = await mcp_client.post("/mcp", headers=_auth(""), json=_rpc("tools/list"))
    assert "error" in response.json()


async def test_invalid_json_is_parse_error(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post(
        "/mcp",
        headers={**_auth(), "Content-Type": "application/json"},
        content=b"{not json",
    )
    assert response.json()["error"]["code"] == -32700


async def test_malformed_request_is_invalid_request(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post("/mcp", headers=_auth(), json={"method": "tools/list"})
    assert response.json()["error"]["code"] == -32600


async def test_unknown_method_is_method_not_found(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post("/mcp", headers=_auth(), json=_rpc("resources/list"))
    assert response.json()["error"]["code"] == -32601


async def test_call_formula_hint_gives_hint_not_answer(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post(
        "/mcp",
        headers=_auth(),
        json=_rpc(
            "tools/call", {"name": "formula_hint", "arguments": {"query": "去括号这一步我不会"}}
        ),
    )
    result = response.json()["result"]
    assert result["isError"] is False
    text = result["content"][0]["text"]
    assert "括号" in text
    assert result["content"][0]["type"] == "text"


async def test_call_unit_convert(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post(
        "/mcp",
        headers=_auth(),
        json=_rpc(
            "tools/call",
            {
                "name": "unit_convert",
                "arguments": {"value": 0.5, "from_unit": "m", "to_unit": "cm"},
            },
        ),
    )
    result = response.json()["result"]
    assert result["isError"] is False
    assert "50 cm" in result["content"][0]["text"]


async def test_call_unit_convert_dimension_mismatch_is_tool_error(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post(
        "/mcp",
        headers=_auth(),
        json=_rpc(
            "tools/call",
            {"name": "unit_convert", "arguments": {"value": 1, "from_unit": "m", "to_unit": "kg"}},
        ),
    )
    result = response.json()["result"]
    assert result["isError"] is True
    assert "量纲" in result["content"][0]["text"]


async def test_call_missing_required_argument(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post(
        "/mcp", headers=_auth(), json=_rpc("tools/call", {"name": "formula_hint", "arguments": {}})
    )
    body = response.json()
    assert body["error"]["code"] == -32602
    assert "query" in body["error"]["message"]


async def test_call_unknown_tool(mcp_client: AsyncClient) -> None:
    response = await mcp_client.post(
        "/mcp", headers=_auth(), json=_rpc("tools/call", {"name": "shell_exec", "arguments": {}})
    )
    assert response.json()["error"]["code"] == -32602
