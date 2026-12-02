"""一次回答的链路（第 5 课十一步）：准备阶段可回真状态码，流开始后只发事件。

分界线 = 第一个事件产生那一刻。prepare() 里的失败走 404/409/400/503；
stream_answer() 里的一切失败以 error 事件收尾，已发片段保留并落库 truncated=true。
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncGenerator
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
    ToolResult,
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
    started_at: float


async def prepare(
    session: AsyncSession, principal: Principal, session_id: str, question: str
) -> PreparedAsk:
    """第 1–9 步。提问先落库（下一轮历史含本轮），检索与组装随后，全部进程内或数据库。"""
    started_at = asyncio.get_running_loop().time()
    settings = get_settings()
    chat = await sessions_service.get_owned(session, session_id, principal, for_update=True)
    if chat.closed_at is not None:
        raise ApiError(ErrorCode.STATE_NOT_ALLOWED, "会话已关闭，不能继续提问")
    agent = await agents_repo.get_in_class(session, chat.agent_id, chat.class_id)
    if agent is None:
        raise ApiError(ErrorCode.NOT_FOUND)

    candidates = await agents_repo.list_bound_skills(session, agent.id, chat.class_id)
    skill = pick_skill(candidates, question)

    question_message_id = new_ulid()
    messages_repo.add(
        session, Message(id=question_message_id, session_id=chat.id, role="user", content=question)
    )
    if not await messages_repo.has_user_message(session, chat.id):
        title = question[: settings.ASSISTANT_TITLE_CHARS]
        if title.strip():
            await sessions_repo.set_title(session, chat.id, title)
    await session.flush()

    evidence = await gather_evidence(session, chat.class_id, agent.id, question, skill)

    answer = load_prompt(ANSWER_PROMPT)
    system = build_system(agent.prompt, skill, bool(evidence))
    user_message = build_user_message(question, evidence)
    rows = await messages_repo.list_before(session, chat.id, question_message_id)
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
        started_at=started_at,
    )


async def stream_answer(
    session: AsyncSession, principal: Principal, prepared: PreparedAsk
) -> AsyncGenerator[SseEvent, None]:
    """第 8–11 步：meta 先到，delta 增量，ping 保活，done/error 收尾。

    命中技能声明了外部工具时先走工具轮（模型提议、宿主执行），meta.tool_calls
    先于第一个正文分片；超限优雅降级——撤掉工具声明用已有信息流式作答。
    """
    settings = get_settings()
    loop = asyncio.get_running_loop()
    total_started = prepared.started_at
    deadline = total_started + settings.ASSISTANT_FIRST_DELTA_TIMEOUT
    ping_seconds = float(settings.ASSISTANT_PING_SECONDS)
    citations = [item.citation() for item in prepared.evidence]
    first_delta_timeout = ApiError(ErrorCode.LLM_UNREACHABLE, "回答未完成：等待模型响应超时")

    async def run_tools() -> tuple[list[tools.CallOutcome], list[ToolResult]]:
        candidates, outcomes, tool_results = await tools.prepare_tools(
            session, principal, prepared.chat, prepared.skill
        )
        if candidates:
            loop_outcomes, loop_results = await tools.run_loop(
                session,
                principal,
                prepared.chat,
                prepared.messages,
                candidates,
                prepared.prompt_version,
            )
            outcomes.extend(loop_outcomes)
            tool_results.extend(loop_results)
        return outcomes, tool_results

    tool_task = asyncio.create_task(run_tools())
    producer_task: asyncio.Task[tuple[bool, ApiError | None]] | None = None
    try:
        try:
            while not tool_task.done():
                remaining = deadline - loop.time()
                if remaining <= 0:
                    tool_task.cancel()
                    await asyncio.gather(tool_task, return_exceptions=True)
                    raise first_delta_timeout
                done, _ = await asyncio.wait({tool_task}, timeout=min(ping_seconds, remaining))
                if not done and loop.time() < deadline:
                    yield "ping", {}
            outcomes, tool_results = tool_task.result()
            if loop.time() >= deadline:
                raise first_delta_timeout
        except ApiError as exc:
            class_id, session_id = prepared.chat.class_id, prepared.chat.id
            if exc is first_delta_timeout:
                await session.rollback()
            await ask_logs.record(
                session,
                class_id=class_id,
                user_id=principal.user_id,
                session_id=session_id,
                outcome="failed",
                hits=len(citations),
                question_len=prepared.question_len,
                latency_ms=int((loop.time() - total_started) * 1000),
                prompt_version=prepared.prompt_version,
            )
            await session.commit()
            yield "error", {"code": int(exc.code), "message": exc.message}
            return

        messages: list[dict[str, Any]] = list(prepared.messages)
        if tool_results:
            # 工具返回进用户消息数据位，永不进系统消息（06 §2、课件 security 页）
            messages[-1] = {
                "role": "user",
                "content": build_user_message(prepared.question, prepared.evidence, tool_results),
            }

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
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=1)
        changed = asyncio.Event()

        async def produce() -> tuple[bool, ApiError | None]:
            try:
                async with contextlib.aclosing(
                    llm.stream_chat(messages, prompt_version=prepared.prompt_version)
                ) as stream:
                    async for text in stream:
                        await queue.put(text)
                        changed.set()
            except llm.OutputLimitError:
                return True, None
            except ApiError as exc:
                return False, exc
            except Exception:
                logger.exception("llm_stream_failed")
                return False, ApiError(ErrorCode.LLM_UNREACHABLE)
            return False, None

        producer_task = asyncio.create_task(produce())
        # 终态由任务报告，正文队列满时也可以结束。
        producer_task.add_done_callback(lambda _: changed.set())
        final_text = ""
        got_first = False
        failure: ApiError | None = None
        truncated = False
        while True:
            timeout = ping_seconds
            if not got_first:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    failure = first_delta_timeout
                    break
                timeout = min(timeout, remaining)
            try:
                text = queue.get_nowait()
            except asyncio.QueueEmpty:
                if producer_task.cancelled():
                    failure = ApiError(ErrorCode.LLM_UNREACHABLE)
                    break
                if producer_task.done():
                    truncated, failure = producer_task.result()
                    break
                changed.clear()
                try:
                    await asyncio.wait_for(changed.wait(), timeout)
                except TimeoutError:
                    if got_first or loop.time() < deadline:
                        yield "ping", {}
                continue
            piece = filtr.feed(text)
            final_text += piece
            if piece:
                got_first = True
                yield "delta", {"text": piece}

        tail = filtr.flush() if got_first or failure is None else ""
        final_text += tail
        if tail:
            yield "delta", {"text": tail}

        latency_ms = int((loop.time() - total_started) * 1000)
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
                    truncated=truncated,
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
            yield (
                "done",
                {
                    "message_id": prepared.assistant_message_id,
                    "citations": citations,
                    "truncated": truncated,
                },
            )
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
    finally:
        for pending_task in (tool_task, producer_task):
            if pending_task is not None and not pending_task.done():
                pending_task.cancel()
        for pending_task in (tool_task, producer_task):
            if pending_task is not None:
                await asyncio.gather(pending_task, return_exceptions=True)
