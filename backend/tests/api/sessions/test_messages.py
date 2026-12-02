"""POST /api/v1/sessions/{id}/messages：SSE 流式回答。

规约依据：assistant-stream/spec.md CV-04 / CV-06 … CV-15 / CV-17。
模型全部用确定性替身（monkeypatch llm.stream_chat / _stream_once），不打外网。
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

import pytest
from app.integrations import llm
from app.models import AskLog, Message, Session
from app.repositories.base import session_scope
from app.services.assistant import pipeline
from app.services.auth import resolve_principal
from httpx import AsyncClient
from sqlalchemy import select

from tests.support import World, login, parse_sse, stub_stream


async def _new_session(client: AsyncClient, agent_id: str) -> str:
    response = await client.post("/api/v1/sessions", json={"agent_id": agent_id})
    assert response.status_code == 201
    return str(response.json()["data"]["id"])


async def _ask(client: AsyncClient, session_id: str, content: str) -> list[tuple[str, dict]]:
    response = await client.post(
        f"/api/v1/sessions/{session_id}/messages", json={"content": content}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    return parse_sse(response.text)


async def _messages(session_id: str) -> list[Message]:
    async with session_scope() as session:
        result = await session.execute(
            select(Message).where(Message.session_id == session_id).order_by(Message.id.asc())
        )
        return list(result.scalars().all())


async def test_cv08_stream_with_citations(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "stream_chat", stub_stream(["先看这一步[1]", "，再检查符号。"]))
    await login(client, "student-a@campus.test")
    session_id = await _new_session(client, world.agent_a)
    events = await _ask(client, session_id, "这道方程怎么去括号")

    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert names[1:-1] == ["delta", "delta"]
    meta = events[0][1]
    assert meta["status"] == "ok"
    assert meta["skill"] == {"name": "数学解题引导"}
    citations = meta["citations"]
    assert citations and all(c["material_id"] == world.material_math for c in citations)
    assert [c["n"] for c in citations] == list(range(1, len(citations) + 1))
    assert events[-1][1]["citations"] == citations

    joined = "".join(str(payload["text"]) for name, payload in events if name == "delta")
    rows = await _messages(session_id)
    assert [row.role for row in rows] == ["user", "assistant"]
    assert rows[1].content == joined
    assert rows[1].skill_name == "数学解题引导"
    assert rows[1].truncated is False
    assert events[-1][1]["message_id"] == rows[1].id == meta["message_id"]


async def test_cv09_fake_marks_stripped(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "stream_chat", stub_stream(["对[1]错[3]，伪造[9]。"]))
    await login(client, "student-a@campus.test")
    session_id = await _new_session(client, world.agent_a)
    events = await _ask(client, session_id, "这道方程怎么去括号")

    done = events[-1][1]
    assert [c["n"] for c in done["citations"]] == [1]
    rows = await _messages(session_id)
    assert rows[1].content == "对[1]错，伪造。"
    joined = "".join(str(p["text"]) for n, p in events if n == "delta")
    assert joined == rows[1].content


async def test_cv10_no_hit_still_answers(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "stream_chat", stub_stream(["落空[1]也要按角色作答。"]))
    await login(client, "teacher-a@campus.test")
    empty_agent = await client.post(
        "/api/v1/agents", json={"name": "空绑定助教", "prompt": "你是助教。"}
    )
    agent_id = empty_agent.json()["data"]["id"]

    await login(client, "student-a@campus.test")
    session_id = await _new_session(client, agent_id)
    events = await _ask(client, session_id, "这道方程怎么去括号")

    meta = events[0][1]
    assert meta["status"] == "ok"
    assert meta["citations"] == []
    assert meta["skill"] is None
    rows = await _messages(session_id)
    assert rows[1].content == "落空也要按角色作答。"
    assert "资料中未找到相关内容" not in rows[1].content

    async with session_scope() as session:
        logs = (
            (await session.execute(select(AskLog).where(AskLog.session_id == session_id)))
            .scalars()
            .all()
        )
    assert [log.outcome for log in logs] == ["no_hit"]


async def test_cv04_question_length_bounds(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "stream_chat", stub_stream(["答"]))
    await login(client, "student-a@campus.test")
    session_id = await _new_session(client, world.agent_a)

    for bad in ("问", "问" * 501):
        response = await client.post(
            f"/api/v1/sessions/{session_id}/messages", json={"content": bad}
        )
        assert response.status_code == 400
        body = response.json()
        assert body["code"] == 1001
        assert "2–500" in body["message"]
    assert await _messages(session_id) == []

    for good in ("问题", "问" * 500):
        events = await _ask(client, session_id, good)
        assert events[-1][0] == "done"


async def test_cv06_closed_session_conflict(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: list[object] = []
    monkeypatch.setattr(llm, "stream_chat", stub_stream(["答"], captured))
    await login(client, "student-a@campus.test")
    session_id = await _new_session(client, world.agent_a)
    async with session_scope() as session:
        row = (await session.execute(select(Session).where(Session.id == session_id))).scalar_one()
        from datetime import UTC, datetime

        row.closed_at = datetime.now(UTC)
        await session.commit()

    response = await client.post(
        f"/api/v1/sessions/{session_id}/messages", json={"content": "还能问吗"}
    )
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == 1401
    assert "会话已关闭" in body["message"]
    assert await _messages(session_id) == []
    assert captured == []


async def test_cv07_title_rewritten_once(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "stream_chat", stub_stream(["答"]))
    await login(client, "student-a@campus.test")
    session_id = await _new_session(client, world.agent_a)
    question = "这是一道关于去括号与通分的综合应用题，请问第一步应该先检查什么位置才对呢？"
    assert len(question) > 24
    await _ask(client, session_id, question)

    detail = await client.get(f"/api/v1/sessions/{session_id}")
    assert detail.json()["data"]["title"] == question[:24]
    await _ask(client, session_id, "第二问换个说法")
    detail = await client.get(f"/api/v1/sessions/{session_id}")
    assert detail.json()["data"]["title"] == question[:24]


async def test_cv12_slow_reader_gets_error_after_producer_timeout(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CV-12 生产者在队列满时超时，仍须结束 SSE 并保存已发正文。"""
    closed = asyncio.Event()

    async def generate(*args: object, **kwargs: object) -> AsyncIterator[str]:
        try:
            yield "甲"
            yield "乙"
            async with asyncio.timeout(0):
                yield "丙"
        finally:
            closed.set()

    monkeypatch.setattr(llm, "stream_chat", generate)
    await login(client, "student-a@campus.test")
    session_id = await _new_session(client, world.agent_a)
    async with session_scope() as db:
        principal = await resolve_principal(db, client.cookies["cc_session"])
        assert principal is not None
        prepared = await pipeline.prepare(db, principal, session_id, "怎么去括号")
        async with aclosing(pipeline.stream_answer(db, principal, prepared)) as stream:
            assert (await anext(stream))[0] == "meta"
            assert await anext(stream) == ("delta", {"text": "甲"})
            await asyncio.wait_for(closed.wait(), 2)
            assert await anext(stream) == ("delta", {"text": "乙"})
            name, data = await asyncio.wait_for(anext(stream), 2)
            assert name == "error" and data["code"] == 1501
            with pytest.raises(StopAsyncIteration):
                await anext(stream)
    answer = (await _messages(session_id))[-1]
    assert (answer.content, answer.truncated) == ("甲乙", True)
