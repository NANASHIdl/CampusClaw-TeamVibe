"""消息读写：按会话回放，编号升序（ULID 即时间序）。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Message


def add(session: AsyncSession, row: Message) -> None:
    session.add(row)


async def list_by_session(session: AsyncSession, session_id: str) -> list[Message]:
    result = await session.execute(
        select(Message).where(Message.session_id == session_id).order_by(Message.id.asc())
    )
    return list(result.scalars().all())


async def list_before(session: AsyncSession, session_id: str, message_id: str) -> list[Message]:
    result = await session.execute(
        select(Message)
        .where(Message.session_id == session_id, Message.id <= message_id)
        .order_by(Message.id.asc())
    )
    return list(result.scalars().all())


async def has_user_message(session: AsyncSession, session_id: str) -> bool:
    result = await session.execute(
        select(Message.id).where(Message.session_id == session_id, Message.role == "user").limit(1)
    )
    return result.scalar_one_or_none() is not None
