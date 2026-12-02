"""工具调用记录：只增不改（MC-14）。本模块不提供任何 update/delete。

归属条件写进查询：只取本班记录（AGENTS.md §1.1）。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import McpToolCall


def add(session: AsyncSession, row: McpToolCall) -> None:
    session.add(row)


async def list_recent(session: AsyncSession, class_id: str, limit: int) -> list[McpToolCall]:
    result = await session.execute(
        select(McpToolCall)
        .where(McpToolCall.class_id == class_id)
        .order_by(McpToolCall.created_at.desc(), McpToolCall.id.desc())
        .limit(limit)
    )
    return list(result.scalars().all())
