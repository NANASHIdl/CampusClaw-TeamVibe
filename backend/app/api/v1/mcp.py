"""MCP 管理路由。

准入声明：全部接口 require_role("teacher")（TeacherOnly → 404 1202，MC-02）。
跨班与不存在一律 1301，响应逐字节一致（MC-07）。令牌只进不出：出参仅 has_auth。
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request

from app.core.deps import DbSession, TeacherOnly
from app.core.errors import success
from app.models import McpServer, McpTool
from app.schemas.mcp import McpServerIn, McpServerOut, McpToolCallOut, McpToolOut
from app.services import mcp as mcp_service

router = APIRouter(prefix="/mcp", tags=["mcp"])


def _server_out(server: McpServer, tool_count: int) -> McpServerOut:
    return McpServerOut(
        id=server.id,
        name=server.name,
        base_url=server.base_url,
        connected=server.connected,
        has_auth=bool(server.credential_ref),
        last_error=server.last_error,
        tool_count=tool_count,
        created_at=server.created_at,
    )


def _tool_out(tool: McpTool) -> McpToolOut:
    return McpToolOut(
        name=tool.name,
        description=tool.description,
        input_schema=json.loads(tool.input_schema_json),
    )


@router.get("/servers", summary="MCP 服务器列表（教师）")
async def list_servers(
    request: Request, session: DbSession, principal: TeacherOnly
) -> dict[str, Any]:
    items = await mcp_service.list_servers(session, principal)
    return success(request, [_server_out(item.server, item.tool_count) for item in items])


@router.post("/servers", summary="登记 MCP 服务器（教师，令牌只落服务端）", status_code=201)
async def register_server(
    request: Request, session: DbSession, principal: TeacherOnly, data: McpServerIn
) -> dict[str, Any]:
    server = await mcp_service.register(session, principal, data)
    return success(request, _server_out(server, 0), message="created")


@router.get("/servers/{server_id}", summary="MCP 服务器详情（教师）")
async def read_server(
    server_id: str, request: Request, session: DbSession, principal: TeacherOnly
) -> dict[str, Any]:
    item = await mcp_service.get_server(session, principal, server_id)
    return success(request, _server_out(item.server, item.tool_count))


@router.put("/servers/{server_id}", summary="修改服务器（教师；改地址/令牌重置连接）")
async def update_server(
    server_id: str,
    request: Request,
    session: DbSession,
    principal: TeacherOnly,
    data: McpServerIn,
) -> dict[str, Any]:
    server = await mcp_service.update_server(session, principal, server_id, data)
    item = await mcp_service.get_server(session, principal, server.id)
    return success(request, _server_out(server, item.tool_count))


@router.delete("/servers/{server_id}", summary="删除服务器（教师；调用记录保留）")
async def delete_server(
    server_id: str, request: Request, session: DbSession, principal: TeacherOnly
) -> dict[str, Any]:
    await mcp_service.delete_server(session, principal, server_id)
    return success(request, {"id": server_id})


@router.post(
    "/servers/{server_id}/connect",
    summary="连接：握手+发现，整体替换清单（教师）",
    responses={502: {"description": "无法连接 MCP 服务器（1504）"}},
)
async def connect_server(
    server_id: str, request: Request, session: DbSession, principal: TeacherOnly
) -> dict[str, Any]:
    item = await mcp_service.connect(session, principal, server_id)
    return success(request, _server_out(item.server, item.tool_count))


@router.post("/servers/{server_id}/disconnect", summary="断开：清空清单（教师，幂等）")
async def disconnect_server(
    server_id: str, request: Request, session: DbSession, principal: TeacherOnly
) -> dict[str, Any]:
    server = await mcp_service.disconnect(session, principal, server_id)
    return success(request, _server_out(server, 0))


@router.get("/servers/{server_id}/tools", summary="最近一次发现的工具清单（教师）")
async def list_tools(
    server_id: str, request: Request, session: DbSession, principal: TeacherOnly
) -> dict[str, Any]:
    tools = await mcp_service.list_tools(session, principal, server_id)
    return success(request, [_tool_out(tool) for tool in tools])


@router.get("/tool-calls", summary="本班最近调用记录（教师；只增不改，无修改/删除接口）")
async def list_tool_calls(
    request: Request, session: DbSession, principal: TeacherOnly
) -> dict[str, Any]:
    rows = await mcp_service.list_tool_calls(session, principal)
    return success(
        request,
        [
            McpToolCallOut(
                id=row.id,
                tool_ref=row.tool_ref,
                server_name=row.server_name,
                tool_name=row.tool_name,
                status=row.status,
                detail=row.detail,
                user_id=row.user_id,
                session_id=row.session_id,
                round=row.round,
                created_at=row.created_at,
            )
            for row in rows
        ],
    )
