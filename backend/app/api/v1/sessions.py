"""会话与流式提问路由。

准入声明：需登录（get_current_user / CurrentUser）；会话级还要求本人 + 本班，
双重过滤写在 repositories/sessions.py 的查询里。班级由服务端会话决定。

SSE：prepare() 的失败走真状态码（404/409/400/503）；第一个事件之后一律 200 + 事件流。
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.core.deps import CurrentUser, DbSession
from app.core.errors import success
from app.models import Message, Session
from app.schemas.assistant import (
    AskIn,
    MessageOut,
    SessionDetailOut,
    SessionIn,
    SessionOut,
)
from app.services import sessions as sessions_service
from app.services.assistant import pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sessions", tags=["assistant"])


def _session_out(row: Session) -> SessionOut:
    return SessionOut.model_validate(row, from_attributes=True)


def _message_out(row: Message) -> MessageOut:
    return MessageOut(
        id=row.id,
        role=row.role,
        content=row.content,
        citations=sessions_service.citations_of(row),
        skill_name=row.skill_name,
        prompt_version=row.prompt_version,
        truncated=row.truncated,
        created_at=row.created_at,
    )


@router.post("", summary="建会话（选定本班已启用智能体）", status_code=201)
async def create_session(
    request: Request, session: DbSession, principal: CurrentUser, data: SessionIn
) -> dict[str, Any]:
    row = await sessions_service.create_session(session, principal, data.agent_id)
    return success(request, _session_out(row), message="created")


@router.get("", summary="我的会话列表（本人 + 本班，按更新时间倒序）")
async def list_sessions(
    request: Request, session: DbSession, principal: CurrentUser
) -> dict[str, Any]:
    rows = await sessions_service.list_sessions(session, principal)
    return success(request, [_session_out(row) for row in rows])


@router.get("/{session_id}", summary="会话详情与消息回放（他人/跨班按不存在）")
async def read_session(
    session_id: str, request: Request, session: DbSession, principal: CurrentUser
) -> dict[str, Any]:
    row, messages = await sessions_service.read_session(session, principal, session_id)
    detail = SessionDetailOut(
        **_session_out(row).model_dump(), messages=[_message_out(m) for m in messages]
    )
    return success(request, detail)


@router.post(
    "/{session_id}/messages",
    summary="提问（SSE：meta → delta×n → done，等待期 ping，失败 error）",
    responses={
        404: {"description": "会话不存在 / 他人 / 跨班（1301）"},
        409: {"description": "会话已关闭（1401）"},
        400: {"description": "提问长度须为 2–500 字（1001）"},
        503: {"description": "流开始前依赖不可达（1501/1503）"},
    },
)
async def create_message(
    session_id: str,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
    data: AskIn,
) -> StreamingResponse:
    prepared = await pipeline.prepare(session, principal, session_id, data.content)

    async def frames() -> AsyncIterator[str]:
        try:
            async with aclosing(pipeline.stream_answer(session, principal, prepared)) as events:
                async for name, payload in events:
                    yield f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except Exception:
            logger.exception("sse_failed")
            yield ('event: error\ndata: {"code":1503,"message":"服务暂时不可用，请稍后再试"}\n\n')

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
