"""MCP 出站只向验证过的目标发请求（安全规范 §8）。"""

from __future__ import annotations

import asyncio
import socket

import httpx
import pytest
from app.core.config import get_settings
from app.integrations import mcp


async def test_empty_allowlist_denies_before_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ALLOWED_OUTBOUND_HOSTS", "")
    with pytest.raises(mcp.McpConnectError, match="白名单"):
        await mcp.connect("https://tools.example.org", "")


@pytest.mark.parametrize("address", ["127.0.0.1", "169.254.169.254", "192.168.1.2", "::1"])
async def test_non_public_resolution_denied(address: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ALLOWED_OUTBOUND_HOSTS", "tools.example.org")

    async def resolve(*args: object, **kwargs: object) -> list[tuple]:
        return [(0, socket.SOCK_STREAM, 0, "", (address, 443))]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
    with pytest.raises(mcp.McpConnectError, match="保留"):
        await mcp.connect("https://tools.example.org", "")


async def test_connection_uses_checked_address_and_preserves_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "ALLOWED_OUTBOUND_HOSTS", "tools.example.org")

    async def resolve(*args: object, **kwargs: object) -> list[tuple]:
        return [(0, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 443))]

    def request(req: httpx.Request) -> httpx.Response:
        assert req.url.host == "93.184.216.34"
        assert req.headers["Host"] == "tools.example.org"
        assert req.extensions["sni_hostname"] == "tools.example.org"
        return httpx.Response(200, json={"result": {"tools": []}})

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
    monkeypatch.setattr(
        mcp, "_make_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(request))
    )
    assert await mcp.connect("https://tools.example.org", "") == []
