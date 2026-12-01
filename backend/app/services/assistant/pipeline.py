"""一次回答的链路（第 5 课十一步）：准备阶段可回真状态码，流开始后只发事件。

分界线 = 第一个事件产生那一刻。prepare() 里的失败走 404/409/400/503；
stream_answer() 里的一切失败以 error 事件收尾，已发片段保留并落库 truncated=true。
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.core.ids import new_ulid
from app.integrations import llm
from app.models import Message, Session, Skill, TutorAgent
from app.repositories import agents as agents_repo
from app.repositories import ask_logs
from app.repositories import messages as messages_repo
from app.repositories import sessions as sessions_repo
from app.services import sessions as sessions_service
from app.services.assistant import tools
from app.services.assistant.assembly import (
    ANSWER_PROMPT,
    CitationFilter,
    build_messages,
    build_system,
    build_user_message,
)
from app.services.assistant.prompts import load_prompt
from app.services.assistant.retrieval import Evidence, gather_evidence
from app.services.assistant.routing import pick_skill
from app.services.auth import Principal

logger = logging.getLogger(__name__)

SseEvent = tuple[str, dict[str, object]]


@dataclass(frozen=True, slots=True)
class PreparedAsk:
    chat: Session
    agent: TutorAgent
    skill: Skill | None
    evidence: list[Evidence]
    messages: list[dict[str, str]]
    assistant_message_id: str
    prompt_version: int
    question_len: int
    question: str


async def prepare(
    session: AsyncSession, principal: Principal, session_id: str, question: str
) -> PreparedAsk:
    """第 1–9 步。提问先落库（下一轮历史含本轮），检索与组装随后，全部进程内或数据库。"""
    settings = get_settings()
    chat = await sessions_service.get_owned(session, session_id, principal)
    if chat.closed_at is not None:
        raise ApiError(ErrorCode.STATE_NOT_ALLOWED, "会话已关闭，不能继续提问")
    agent = await agents_repo.get_in_class(session, chat.agent_id, chat.class_id)
    if agent is None:
        raise ApiError(ErrorCode.NOT_FOUND)

    candidates = await agents_repo.list_bound_skills(session, agent.id, chat.class_id)
    skill = pick_skill(candidates, question)

    messages_repo.add(
        session, Message(id=new_ulid(), session_id=chat.id, role="user", content=question)
    )
    if chat.title == sessions_service.PLACEHOLDER_TITLE:
        title = question[: settings.ASSISTANT_TITLE_CHARS]
        if title.strip():
            await sessions_repo.set_title(session, chat.id, title)
    await session.flush()

    evidence = await gather_evidence(session, chat.class_id, agent.id, question, skill)

    answer = load_prompt(ANSWER_PROMPT)
    system = build_system(agent.prompt, skill, bool(evidence))
    user_message = build_user_message(question, evidence)
    rows = await messages_repo.list_by_session(session, chat.id)
    context = build_messages(rows, user_message)
    await session.commit()

    return PreparedAsk(
        chat=chat,
        agent=agent,
        skill=skill,
        evidence=evidence,
        messages=[{"role": "system", "content": system}, *context],
        assistant_message_id=new_ulid(),
        prompt_version=answer.version,
        question_len=len(question),
        question=question,
    )


async def stream_answer(
    session: AsyncSession, principal: Principal, prepared: PreparedAsk
) -> AsyncIterator[SseEvent]:
    """第 8–11 步：meta 先到，delta 增量，ping 保活，done/error 收尾。

    命中技能声明了外部工具时先走工具轮（模型提议、宿主执行），meta.tool_calls
    先于第一个正文分片；超限优雅降级——撤掉工具声明用已有信息流式作答。
    """
    settings = get_settings()
    total_started = time.monotonic()
    citations = [item.citation() for item in prepared.evidence]

    candidates, outcomes, tool_results = await tools.prepare_tools(
        session, principal, prepared.chat, prepared.skill
    )
    if candidates:
        loop_task = asyncio.create_task(
            tools.run_loop(
                session,
                principal,
                prepared.chat,
                prepared.messages,
                candidates,
                prepared.prompt_version,
            )
        )
        while not loop_task.done():
            done, _ = await asyncio.wait(
                {loop_task}, timeout=float(settings.ASSISTANT_PING_SECONDS)
            )
            if not done:
                yield "ping", {}
        try:
            loop_outcomes, loop_results = loop_task.result()
        except ApiError as exc:
            await ask_logs.record(
                session,
                class_id=prepared.chat.class_id,
                user_id=principal.user_id,
                session_id=prepared.chat.id,
                outcome="failed",
                hits=len(citations),
                question_len=prepared.question_len,
                latency_ms=int((time.monotonic() - total_started) * 1000),
                prompt_version=prepared.prompt_version,
            )
            await session.commit()
            yield "error", {"code": int(exc.code), "message": exc.message}
            return
        outcomes.extend(loop_outcomes)
        tool_results.extend(loop_results)

    messages: list[dict[str, Any]] = list(prepared.messages)
    if tool_results:
        # 工具返回进用户消息数据位，永不进系统消息（06 §2、课件 security 页）
        messages[-1] = {
            "role": "user",
            "content": build_user_message(prepared.question, prepared.evidence, tool_results),
        }

    started = time.monotonic()
    meta: dict[str, object] = {
        "status": "ok",
        "message_id": prepared.assistant_message_id,
        "prompt_version": prepared.prompt_version,
        "skill": {"name": prepared.skill.name} if prepared.skill else None,
        "citations": citations,
    }
    if outcomes:
        meta["tool_calls"] = [item.event() for item in outcomes]
    yield "meta", meta

    filtr = CitationFilter({item.n for item in prepared.evidence})
    queue: asyncio.Queue[tuple[str, object]] = asyncio.Queue()

    async def produce() -> None:
        try:
            async for text in llm.stream_chat(messages, prompt_version=prepared.prompt_version):
                queue.put_nowait(("delta", text))
            queue.put_nowait(("end", None))
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("llm_stream_failed")
            queue.put_nowait(("error", ApiError(ErrorCode.LLM_UNREACHABLE)))

    task = asyncio.create_task(produce())
    final_text = ""
    got_first = False
    failure: ApiError | None = None

    while True:
        elapsed = time.monotonic() - started
        timeout = float(settings.ASSISTANT_PING_SECONDS)
        if not got_first:
            timeout = min(timeout, max(settings.ASSISTANT_FIRST_DELTA_TIMEOUT - elapsed, 0.01))
        try:
            kind, payload = await asyncio.wait_for(queue.get(), timeout)
        except TimeoutError:
            if (
                not got_first
                and time.monotonic() - started >= settings.ASSISTANT_FIRST_DELTA_TIMEOUT
            ):
                failure = ApiError(ErrorCode.LLM_UNREACHABLE, "回答未完成：等待模型响应超时")
                break
            yield "ping", {}
            continue
        if kind == "delta":
            got_first = True
            piece = filtr.feed(str(payload))
            final_text += piece
            if piece:
                yield "delta", {"text": piece}
        elif kind == "end":
            break
        else:
            failure = (
                payload if isinstance(payload, ApiError) else ApiError(ErrorCode.LLM_UNREACHABLE)
            )
            break

    if failure is not None:
        task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    final_text += filtr.flush()

    latency_ms = int((time.monotonic() - total_started) * 1000)
    skill_name = prepared.skill.name if prepared.skill else None
    if failure is None:
        messages_repo.add(
            session,
            Message(
                id=prepared.assistant_message_id,
                session_id=prepared.chat.id,
                role="assistant",
                content=final_text,
                citations_json=json.dumps(citations, ensure_ascii=False),
                skill_name=skill_name,
                prompt_version=prepared.prompt_version,
                truncated=False,
            ),
        )
        await sessions_repo.touch(session, prepared.chat.id)
        await ask_logs.record(
            session,
            class_id=prepared.chat.class_id,
            user_id=principal.user_id,
            session_id=prepared.chat.id,
            outcome="ok" if citations else "no_hit",
            hits=len(citations),
            question_len=prepared.question_len,
            latency_ms=latency_ms,
            prompt_version=prepared.prompt_version,
        )
        await session.commit()
        logger.info(
            "ask_done",
            extra={
                "class_id": prepared.chat.class_id,
                "hits": len(citations),
                "latency_ms": latency_ms,
                "prompt_version": prepared.prompt_version,
            },
        )
        yield "done", {"message_id": prepared.assistant_message_id, "citations": citations}
    else:
        if final_text:
            messages_repo.add(
                session,
                Message(
                    id=prepared.assistant_message_id,
                    session_id=prepared.chat.id,
                    role="assistant",
                    content=final_text,
                    citations_json=json.dumps(citations, ensure_ascii=False),
                    skill_name=skill_name,
                    prompt_version=prepared.prompt_version,
                    truncated=True,
                ),
            )
        await ask_logs.record(
            session,
            class_id=prepared.chat.class_id,
            user_id=principal.user_id,
            session_id=prepared.chat.id,
            outcome="failed",
            hits=len(citations),
            question_len=prepared.question_len,
            latency_ms=latency_ms,
            prompt_version=prepared.prompt_version,
        )
        await session.commit()
        message = "回答未完成，已保留已生成部分" if final_text else failure.message
        yield "error", {"code": int(failure.code), "message": message}
