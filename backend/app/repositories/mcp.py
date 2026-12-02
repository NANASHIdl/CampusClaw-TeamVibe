"""MCP 服务器登记与工具清单缓存。归属条件写进查询（AGENTS.md §1.1）。

credential_ref 只引用部署环境中的密钥，本模块只读写非机密标识。
"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import McpServer, McpTool
from app.repositories.base import affected_rows


def add_server(session: AsyncSession, server: McpServer) -> None:
    session.add(server)


async def get_server_in_class(
    session: AsyncSession, server_id: str, class_id: str
) -> McpServer | None:
    result = await session.execute(
        select(McpServer).where(McpServer.id == server_id, McpServer.class_id == class_id)
    )
    return result.scalar_one_or_none()


async def get_server_by_name(session: AsyncSession, class_id: str, name: str) -> McpServer | None:
    result = await session.execute(
        select(McpServer).where(McpServer.class_id == class_id, McpServer.name == name)
    )
    return result.scalar_one_or_none()


async def list_servers_in_class(session: AsyncSession, class_id: str) -> list[McpServer]:
    result = await session.execute(
        select(McpServer).where(McpServer.class_id == class_id).order_by(McpServer.id.asc())
    )
    return list(result.scalars().all())


async def server_name_taken(
    session: AsyncSession, class_id: str, name: str, exclude_id: str | None = None
) -> bool:
    statement = select(McpServer.id).where(McpServer.class_id == class_id, McpServer.name == name)
    if exclude_id is not None:
        statement = statement.where(McpServer.id != exclude_id)
    result = await session.execute(statement.limit(1))
    return result.first() is not None


async def delete_server_in_class(session: AsyncSession, server_id: str, class_id: str) -> int:
    result = await session.execute(
        delete(McpServer).where(McpServer.id == server_id, McpServer.class_id == class_id)
    )
    return affected_rows(result)


async def list_tools(session: AsyncSession, server_id: str) -> list[McpTool]:
    result = await session.execute(
        select(McpTool).where(McpTool.server_id == server_id).order_by(McpTool.name.asc())
    )
    return list(result.scalars().all())


async def tool_in_catalog(session: AsyncSession, server_id: str, tool_name: str) -> bool:
    result = await session.execute(
        select(McpTool.id).where(McpTool.server_id == server_id, McpTool.name == tool_name).limit(1)
    )
    return result.first() is not None


async def get_tool(session: AsyncSession, server_id: str, tool_name: str) -> McpTool | None:
    result = await session.execute(
        select(McpTool).where(McpTool.server_id == server_id, McpTool.name == tool_name)
    )
    return result.scalar_one_or_none()


async def replace_tools(session: AsyncSession, server_id: str, tools: list[McpTool]) -> None:
    """连接成功＝整体替换：先清后写，连续连接两次清单不翻倍。"""
    await session.execute(delete(McpTool).where(McpTool.server_id == server_id))
    session.add_all(tools)


async def clear_tools(session: AsyncSession, server_id: str) -> None:
    await session.execute(delete(McpTool).where(McpTool.server_id == server_id))
