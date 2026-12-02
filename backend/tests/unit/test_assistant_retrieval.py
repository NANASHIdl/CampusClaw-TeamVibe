"""绑定材料内检索：范围、学科过滤、编号与截断（第 5 课第 6–7 步）。"""

from __future__ import annotations

from datetime import timedelta

import pytest
from app.core.config import get_settings
from app.core.ids import new_ulid
from app.models import Chunk, Material, Skill, TutorAgent
from app.models import Session as ChatSession
from app.repositories import ask_logs
from app.repositories.base import session_scope
from app.repositories.chunks import KEYWORD_CANDIDATE_LIMIT
from app.services.assistant.retrieval import gather_evidence
from sqlalchemy import select

from tests.support import World


async def _math_skill(world: World) -> Skill:
    async with session_scope() as session:
        result = await session.execute(select(Skill).where(Skill.id == world.skill_math))
        return result.scalar_one()


async def test_evidence_only_from_bound_materials(world: World) -> None:
    skill = await _math_skill(world)
    async with session_scope() as session:
        evidence = await gather_evidence(
            session, world.class_a, world.agent_a, "这道方程怎么去括号", skill
        )
    assert evidence
    assert all(item.material_id == world.material_math for item in evidence)
    assert [item.n for item in evidence] == list(range(1, len(evidence) + 1))
    assert evidence[0].citation()["title"] == "数学自学笔记"


async def test_subject_filter_drops_other_subject_titles(world: World) -> None:
    skill = await _math_skill(world)
    async with session_scope() as session:
        result = await session.execute(select(Skill).where(Skill.id == world.skill_chinese))
        chinese = result.scalar_one()
        # 提问命中数学正文，但技能学科是语文 → 标题不含「语文」的全部被过滤
        evidence = await gather_evidence(
            session, world.class_a, world.agent_a, "这道方程怎么去括号", chinese
        )
    assert evidence == []
    assert skill.subject_text == "数学"


async def test_empty_bindings_never_fall_back_to_whole_class(world: World) -> None:
    async with session_scope() as session:
        agent = TutorAgent(
            id=new_ulid(), class_id=world.class_a, name="空绑定助教", prompt="", enabled=True
        )
        session.add(agent)
        await session.flush()
        evidence = await gather_evidence(session, world.class_a, agent.id, "方程去括号", None)
    assert evidence == []


async def test_top_k_and_truncation(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ASSISTANT_TOP_K", 2)
    monkeypatch.setattr(get_settings(), "ASSISTANT_SNIPPET_CHARS", 10)
    async with session_scope() as session:
        for index in range(1, 4):
            session.add(
                Chunk(
                    id=new_ulid(),
                    material_id=world.material_math,
                    class_id=world.class_a,
                    chunk_index=index,
                    content=f"方程第{index}段：去括号要把系数乘到每一项。",
                    char_count=20,
                    char_start=0,
                    char_end=20,
                )
            )
        await session.flush()
        evidence = await gather_evidence(session, world.class_a, world.agent_a, "方程", None)
    assert len(evidence) == 2
    assert [item.n for item in evidence] == [1, 2]
    assert all(len(item.content) <= 10 for item in evidence)


async def test_ask_log_records_length_not_question(world: World) -> None:
    async with session_scope() as session:
        chat = ChatSession(
            id=new_ulid(), class_id=world.class_a, user_id=world.student_a, agent_id=world.agent_a
        )
        session.add(chat)
        await session.flush()
        row = await ask_logs.record(
            session,
            class_id=world.class_a,
            user_id=world.student_a,
            session_id=chat.id,
            outcome="no_hit",
            hits=0,
            question_len=9,
            latency_ms=120,
            prompt_version=1,
        )
    assert row.outcome == "no_hit"
    assert row.question_len == 9
    assert not hasattr(row, "question")


async def test_subject_filter_precedes_candidate_limit(world: World) -> None:
    skill = await _math_skill(world)
    async with session_scope() as session:
        math = await session.get(Material, world.material_math)
        chinese = await session.get(Material, world.material_chinese)
        assert math is not None and chinese is not None
        chinese.created_at = math.created_at + timedelta(days=1)
        for index in range(1, KEYWORD_CANDIDATE_LIMIT + 1):
            session.add(
                Chunk(
                    id=new_ulid(),
                    class_id=world.class_a,
                    material_id=world.material_chinese,
                    chunk_index=index,
                    content="方程",
                    char_count=2,
                    char_end=2,
                )
            )
        await session.flush()
        evidence = await gather_evidence(session, world.class_a, world.agent_a, "方程", skill)
    assert evidence and {item.material_id for item in evidence} == {world.material_math}
