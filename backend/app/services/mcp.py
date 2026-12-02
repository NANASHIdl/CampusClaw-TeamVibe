"""MCP 服务器管理：登记/修改/删除/连接/断开/列工具（教师 only）。

连接=握手+发现两步（integrations/mcp.py），成功整体替换清单；任一失败停在
未连接并记可读 last_error，API 回 502 1504，旧清单不动（=最近一次成功发现结果）。
修改地址/凭据引用重置连接状态并清清单；断开清空清单且幂等。
事务边界在本文件（02 §5）；密钥从部署环境解析，出参只回 has_auth。
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.core.ids import new_ulid
from app.integrations import mcp as mcp_client
from app.models import McpServer, McpTool, McpToolCall
from app.repositories import mcp as mcp_repo
from app.repositories import tool_calls as tool_calls_repo
from app.schemas.mcp import McpServerIn
from app.services.auth import Principal


@dataclass(frozen=True, slots=True)
class ServerWithCount:
    server: McpServer
    tool_count: int


def resolve_credential(reference: str, base_url: str) -> str:
    if not reference:
        return ""
    credential = get_settings().MCP_CREDENTIALS_JSON.get(reference)
    if credential is None or credential.base_url.rstrip("/") != base_url:
        raise ApiError(ErrorCode.INVALID_PARAM, "服务器凭据未在部署配置中登记")
    return credential.token.get_secret_value()


def _require_class(principal: Principal) -> str:
    if not principal.class_id:
        raise ApiError(ErrorCode.NOT_FOUND)
    return principal.class_id


async def _get_owned(session: AsyncSession, class_id: str, server_id: str) -> McpServer:
    server = await mcp_repo.get_server_in_class(session, server_id, class_id)
    if server is None:
        raise ApiError(ErrorCode.NOT_FOUND)
    return server


async def list_servers(session: AsyncSession, principal: Principal) -> list[ServerWithCount]:
    class_id = _require_class(principal)
    rows = await mcp_repo.list_servers_in_class(session, class_id)
    result: list[ServerWithCount] = []
    for server in rows:
        tools = await mcp_repo.list_tools(session, server.id)
        result.append(ServerWithCount(server, len(tools)))
    return result


async def get_server(
    session: AsyncSession, principal: Principal, server_id: str
) -> ServerWithCount:
    class_id = _require_class(principal)
    server = await _get_owned(session, class_id, server_id)
    tools = await mcp_repo.list_tools(session, server.id)
    return ServerWithCount(server, len(tools))


async def register(session: AsyncSession, principal: Principal, data: McpServerIn) -> McpServer:
    class_id = _require_class(principal)
    if await mcp_repo.server_name_taken(session, class_id, data.name):
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名服务器")
    reference = data.credential_ref or ""
    resolve_credential(reference, data.base_url)
    server = McpServer(
        id=new_ulid(),
        class_id=class_id,
        name=data.name,
        base_url=data.base_url,
        credential_ref=reference,
        connected=False,
    )
    mcp_repo.add_server(session, server)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名服务器") from None
    return server


async def update_server(
    session: AsyncSession, principal: Principal, server_id: str, data: McpServerIn
) -> McpServer:
    class_id = _require_class(principal)
    server = await _get_owned(session, class_id, server_id)
    if await mcp_repo.server_name_taken(session, class_id, data.name, exclude_id=server_id):
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名服务器")
    reference = server.credential_ref if data.credential_ref is None else data.credential_ref
    resolve_credential(reference, data.base_url)
    endpoint_changed = data.base_url != server.base_url or reference != server.credential_ref
    server.name = data.name
    server.base_url = data.base_url
    server.credential_ref = reference
    if endpoint_changed:
        # 地址/令牌变了，旧连接与旧清单不再可信：重置（MC-04/05 语义）
        server.connected = False
        server.last_error = None
        await mcp_repo.clear_tools(session, server.id)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名服务器") from None
    return server


async def delete_server(session: AsyncSession, principal: Principal, server_id: str) -> None:
    class_id = _require_class(principal)
    await _get_owned(session, class_id, server_id)
    await mcp_repo.delete_server_in_class(session, server_id, class_id)
    await session.commit()


async def connect(session: AsyncSession, principal: Principal, server_id: str) -> ServerWithCount:
    class_id = _require_class(principal)
    server = await _get_owned(session, class_id, server_id)
    try:
        discovered = await mcp_client.connect(
            server.base_url, resolve_credential(server.credential_ref, server.base_url)
        )
    except (mcp_client.McpConnectError, ApiError) as exc:
        server.connected = False
        server.last_error = (exc.message if isinstance(exc, ApiError) else str(exc))[:200]
        await session.commit()
        raise ApiError(ErrorCode.MCP_UNREACHABLE) from None
    rows = [
        McpTool(
            id=new_ulid(),
            server_id=server.id,
            name=tool.name,
            description=tool.description,
            input_schema_json=json.dumps(tool.input_schema, ensure_ascii=False),
        )
        for tool in discovered
    ]
    await mcp_repo.replace_tools(session, server.id, rows)
    server.connected = True
    server.last_error = None
    await session.commit()
    return ServerWithCount(server, len(rows))


async def disconnect(session: AsyncSession, principal: Principal, server_id: str) -> McpServer:
    class_id = _require_class(principal)
    server = await _get_owned(session, class_id, server_id)
    await mcp_repo.clear_tools(session, server.id)
    server.connected = False
    server.last_error = None
    await session.commit()
    return server


async def list_tools(session: AsyncSession, principal: Principal, server_id: str) -> list[McpTool]:
    class_id = _require_class(principal)
    await _get_owned(session, class_id, server_id)
    return await mcp_repo.list_tools(session, server_id)


async def list_tool_calls(session: AsyncSession, principal: Principal) -> list[McpToolCall]:
    class_id = _require_class(principal)
    return await tool_calls_repo.list_recent(session, class_id, get_settings().MCP_AUDIT_LIMIT)
