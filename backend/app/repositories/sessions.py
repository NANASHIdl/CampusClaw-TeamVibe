"""会话读写：本人 + 本班双重过滤写进查询（AGENTS.md §1.1）。"""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Session


async def get_for_user(
    session: AsyncSession, session_id: str, user_id: str, class_id: str, *, for_update: bool = False
) -> Session | None:
    statement = select(Session).where(
        Session.id == session_id,
        Session.user_id == user_id,
        Session.class_id == class_id,
    )
    if for_update:
        statement = statement.with_for_update()
    result = await session.execute(statement)
    return result.scalar_one_or_none()


async def list_for_user(session: AsyncSession, user_id: str, class_id: str) -> list[Session]:
    result = await session.execute(
        select(Session)
        .where(Session.user_id == user_id, Session.class_id == class_id)
        .order_by(Session.updated_at.desc())
    )
    return list(result.scalars().all())


async def set_title(session: AsyncSession, session_id: str, title: str) -> None:
    await session.execute(
        update(Session).where(Session.id == session_id).values(title=title, updated_at=func.now())
    )


async def touch(session: AsyncSession, session_id: str) -> None:
    await session.execute(
        update(Session).where(Session.id == session_id).values(updated_at=func.now())
    )
