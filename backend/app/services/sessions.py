"""会话业务：创建、列表、回放。归属双重过滤（本人 + 本班）写进仓储查询。

1201/1301 同体异码（CV-05）：仓储只回答「拿到 / 没拿到」与「存不存在」，
不返回他人会话行；两种失败的 message/data 完全一致，仅 code 不同。
"""

from __future__ import annotations

import json

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError, ErrorCode
from app.core.ids import new_ulid
from app.models import Message, Session
from app.repositories import agents as agents_repo
from app.repositories import messages as messages_repo
from app.repositories import sessions as sessions_repo
from app.services.auth import Principal

PLACEHOLDER_TITLE = "新会话"


def _require_class(principal: Principal) -> str:
    if not principal.class_id:
        raise ApiError(ErrorCode.NOT_FOUND)
    return principal.class_id


async def get_owned(session: AsyncSession, session_id: str, principal: Principal) -> Session:
    class_id = _require_class(principal)
    row = await sessions_repo.get_for_user(session, session_id, principal.user_id, class_id)
    if row is None:
        exists = await sessions_repo.exists_by_id(session, session_id)
        raise ApiError(ErrorCode.CROSS_CLASS if exists else ErrorCode.NOT_FOUND)
    return row


async def create_session(
    session: AsyncSession, principal: Principal, agent_id: str | None
) -> Session:
    class_id = _require_class(principal)
    if agent_id is not None:
        agent = await agents_repo.get_in_class(session, agent_id, class_id, enabled_only=True)
        if agent is None:
            raise ApiError(ErrorCode.NOT_FOUND)
    else:
        enabled = await agents_repo.list_in_class(session, class_id, enabled_only=True)
        if not enabled:
            raise ApiError(ErrorCode.INVALID_PARAM, "本班暂无可用智能体，请联系教师启用")
        agent = enabled[0]

    row = Session(
        id=new_ulid(),
        class_id=class_id,
        user_id=principal.user_id,
        agent_id=agent.id,
        title=PLACEHOLDER_TITLE,
    )
    session.add(row)
    await session.commit()
    return row


async def list_sessions(session: AsyncSession, principal: Principal) -> list[Session]:
    class_id = _require_class(principal)
    return await sessions_repo.list_for_user(session, principal.user_id, class_id)


async def read_session(
    session: AsyncSession, principal: Principal, session_id: str
) -> tuple[Session, list[Message]]:
    row = await get_owned(session, session_id, principal)
    messages = await messages_repo.list_by_session(session, session_id)
    return row, messages


def citations_of(message: Message) -> list[dict[str, object]]:
    if not message.citations_json:
        return []
    parsed: list[dict[str, object]] = json.loads(message.citations_json)
    return parsed
