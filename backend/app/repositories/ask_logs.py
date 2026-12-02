"""提问观测记录：只记长度与结果，不记提问原文（06 §8）。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_ulid
from app.models import AskLog


async def record(
    session: AsyncSession,
    *,
    class_id: str,
    user_id: str,
    session_id: str,
    outcome: str,
    hits: int,
    question_len: int,
    latency_ms: int,
    prompt_version: int | None,
) -> AskLog:
    row = AskLog(
        id=new_ulid(),
        class_id=class_id,
        user_id=user_id,
        session_id=session_id,
        outcome=outcome,
        hits=hits,
        question_len=question_len,
        latency_ms=latency_ms,
        prompt_version=prompt_version,
    )
    session.add(row)
    await session.flush()
    return row
