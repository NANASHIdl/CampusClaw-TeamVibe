"""MCP 宿主客户端（JSON-RPC 2.0 over HTTP）。

连接=initialize+tools/list 两步，任一失败抛 McpConnectError（可读原因），
由服务层停在未连接并回 502 1504。call_tool 永不抛：传输失败/工具自报错误都
折成 CallResult(ok=False, text=原因)，供调用循环回传模型（失败不静默丢）。

令牌只出现在出站 Authorization 头；日志记 method/ok/latency_ms/host，
不记令牌、参数与返回正文（AGENTS.md §1.3、05 §4）。
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DiscoveredTool:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True, slots=True)
class CallResult:
    ok: bool
    text: str


class McpConnectError(Exception):
    """连接两步中任一步失败；str(exc) 是给用户看的可读原因。"""


def _make_client() -> httpx.AsyncClient:
    # trust_env=False：出站不读机器代理环境变量（NO_PROXY 含 [::1] 时 httpx 解析会崩，
    # 且宿主出站行为不应随开发机代理设置漂移）
    return httpx.AsyncClient(timeout=get_settings().MCP_CALL_TIMEOUT_SECONDS, trust_env=False)


def _endpoint(base_url: str) -> httpx.URL:
    try:
        parsed = httpx.URL(base_url)
    except httpx.InvalidURL:
        raise McpConnectError("MCP 服务器地址格式不正确") from None
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.host
        or parsed.userinfo
        or parsed.query
        or parsed.fragment
    ):
        raise McpConnectError("地址须以 http:// 或 https:// 开头且含主机名")
    allowed = get_settings().allowed_outbound_hosts
    if parsed.host not in allowed:
        raise McpConnectError("MCP 服务器不在出站白名单内")
    if _is_blocked_ip(parsed.host):
        raise McpConnectError("MCP 服务器地址不能是内网或保留 IP")
    return parsed.copy_with(path=parsed.path.rstrip("/") + "/mcp")


def _is_blocked_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return not address.is_global or address.is_multicast


async def _resolve_target(endpoint: httpx.URL) -> str:
    try:
        async with asyncio.timeout(get_settings().MCP_CALL_TIMEOUT_SECONDS):
            records = await asyncio.get_running_loop().getaddrinfo(
                endpoint.host, endpoint.port, type=socket.SOCK_STREAM
            )
    except (OSError, TimeoutError):
        raise McpConnectError("MCP 服务器地址无法解析") from None
    addresses = [str(record[4][0]) for record in records]
    is_demo = (
        get_settings().is_dev
        and endpoint.host == "mcp-demo"
        and endpoint.scheme == "http"
        and endpoint.port == 8090
        and endpoint.path == "/mcp"
    )
    for value in addresses:
        address = ipaddress.ip_address(value)
        if (
            is_demo
            and isinstance(address, ipaddress.IPv4Address)
            and any(
                address in ipaddress.IPv4Network(network)
                for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
            )
        ):
            continue
        if _is_blocked_ip(value):
            raise McpConnectError("MCP 服务器解析到内网或保留 IP")
    if not addresses:
        raise McpConnectError("MCP 服务器解析到内网或保留 IP")
    return addresses[0]


def _log_call(method: str, host: str, started: float, *, ok: bool) -> None:
    logger.info(
        "mcp_call",
        extra={
            "method": method,
            "host": host,
            "ok": ok,
            "latency_ms": int((time.monotonic() - started) * 1000),
        },
    )


async def _rpc(
    client: httpx.AsyncClient,
    endpoint: httpx.URL,
    token: str,
    method: str,
    params: dict[str, Any],
    request_id: int,
) -> dict[str, Any]:
    """发一条 JSON-RPC 请求，返回 result；任何失败抛 McpConnectError。"""
    host = endpoint.host
    started = time.monotonic()
    try:
        address = await _resolve_target(endpoint)
        # 连接使用已经校验的地址，HTTP Host 与 HTTPS 证书仍以白名单域名为准。
        response = await client.post(
            endpoint.copy_with(host=address),
            headers={
                "Host": endpoint.netloc.decode("ascii"),
                "Content-Type": "application/json",
                **({"Authorization": f"Bearer {token}"} if token else {}),
            },
            extensions={"sni_hostname": host},
            follow_redirects=False,
            json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params},
        )
    except httpx.HTTPError:
        _log_call(method, host, started, ok=False)
        raise McpConnectError("服务器不可达（连接失败或超时）") from None
    try:
        body = response.json()
    except ValueError:
        _log_call(method, host, started, ok=False)
        raise McpConnectError("服务器返回的不是合法 JSON") from None
    if response.status_code >= 300 or not isinstance(body, dict) or "error" in body:
        _log_call(method, host, started, ok=False)
        message = ""
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            message = str(body["error"].get("message", "")) if method == "tools/call" else ""
        if response.status_code in {401, 403}:
            raise McpConnectError("鉴权失败：令牌缺失或不正确")
        if token and message:
            message = message.replace(token, "[已隐藏]")
        raise McpConnectError(message or f"服务器返回 HTTP {response.status_code}")
    result = body.get("result") if isinstance(body, dict) else None
    if not isinstance(result, dict):
        _log_call(method, host, started, ok=False)
        raise McpConnectError("服务器响应缺少 result 对象")
    _log_call(method, host, started, ok=True)
    return result


async def connect(base_url: str, token: str) -> list[DiscoveredTool]:
    """握手 + 发现。返回本次清单；失败抛 McpConnectError，调用方不更新任何状态。"""
    endpoint = _endpoint(base_url)
    settings = get_settings()
    async with _make_client() as client:
        await _rpc(
            client,
            endpoint,
            token,
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "clientInfo": {"name": "campusclaw-host", "version": settings.APP_VERSION},
            },
            1,
        )
        result = await _rpc(client, endpoint, token, "tools/list", {}, 2)
    raw_tools = result.get("tools")
    if not isinstance(raw_tools, list):
        raise McpConnectError("工具清单格式不正确（缺少 tools 数组）")
    tools: list[DiscoveredTool] = []
    for item in raw_tools:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise McpConnectError("工具清单格式不正确（条目缺 name）")
        schema = item.get("inputSchema")
        tools.append(
            DiscoveredTool(
                name=item["name"],
                description=str(item.get("description", "")),
                input_schema=schema if isinstance(schema, dict) else {},
            )
        )
    return tools


async def call_tool(base_url: str, token: str, name: str, arguments: dict[str, Any]) -> CallResult:
    """执行一次 tools/call。失败也返回可读原因，不抛异常、不静默丢。"""
    try:
        endpoint = _endpoint(base_url)
        async with _make_client() as client:
            result = await _rpc(
                client, endpoint, token, "tools/call", {"name": name, "arguments": arguments}, 1
            )
    except McpConnectError as exc:
        return CallResult(ok=False, text=str(exc))
    content = result.get("content")
    texts = [
        item["text"]
        for item in (content if isinstance(content, list) else [])
        if isinstance(item, dict)
        and item.get("type") == "text"
        and isinstance(item.get("text"), str)
    ]
    text = "\n".join(texts)
    if token:
        text = text.replace(token, "[已隐藏]")
    if result.get("isError"):
        return CallResult(ok=False, text=text or "工具自报错误（无说明）")
    return CallResult(ok=True, text=text)
