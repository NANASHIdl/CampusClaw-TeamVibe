"""Lecture practice contract, using each test's isolated PostgreSQL schema."""

import asyncio
from datetime import UTC, datetime

import pytest
from app.core.config import get_settings
from app.core.ids import new_ulid
from app.models import Chunk, Material, QuizAttempt
from app.repositories import base
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from tests.support import World, login, strip_request_id

URL = "/api/v1/quiz-attempts"
TERMS = [
    "ALPHA",
    "BRAVO",
    "CHARLIE",
    "DELTA",
    "ECHO",
    "FOXTROT",
    "GOLF",
    "HOTEL",
    "INDIA",
    "JULIET",
    "KILO",
    "LIMA",
]
LECTURE = "".join(
    f"实验编号{i}的标准记号是{term}，用于区分观测记录。" for i, term in enumerate(TERMS)
)


@pytest.fixture
async def lecture(world: World) -> None:
    async with base.session_scope() as db:
        chunk = await db.scalar(select(Chunk).where(Chunk.material_id == world.material_math))
        assert chunk is not None
        chunk.content = LECTURE
        chunk.char_count = chunk.char_end = len(LECTURE)
        await db.commit()


@pytest.mark.parametrize("counts", [(0, 1, 0), (2, 2, 2), (4, 4, 4)])
async def test_quiz_mixed_boundaries(
    client: AsyncClient, world: World, lecture: None, counts: tuple[int, int, int]
) -> None:
    """QZ-01 题型、题量与答案可见性（04 §4）。"""
    await login(client, "student-a@campus.test")
    kinds = ("choice", "blank", "short")
    response = await client.post(
        URL, json={"material_id": world.material_math, **dict(zip(kinds, counts, strict=True))}
    )
    assert response.status_code == 201, response.text
    quiz = response.json()["data"]
    assert quiz["material_id"] == world.material_math and quiz["result"] is None
    assert [question["kind"] for question in quiz["questions"]] == [
        kind for kind, count in zip(kinds, counts, strict=True) for _ in range(count)
    ]
    for question in quiz["questions"]:
        assert set(question) == {"kind", "prompt", "options"}
        assert len(set(question["options"])) == (4 if question["kind"] == "choice" else 0)


async def test_quiz_creation_failures(client: AsyncClient, world: World) -> None:
    """QZ-02–04 请求边界、匿名与资料隔离（03 §2）。"""
    payload = {"material_id": world.material_math}
    assert (await client.post(URL, json=payload)).json()["code"] == 1101
    await login(client, "student-a@campus.test")
    for counts in ({"choice": 0, "blank": 0, "short": 0}, {"choice": 5}):
        response = await client.post(URL, json={**payload, **counts})
        assert (response.status_code, response.json()["code"]) == (400, 1001)
    missing = await client.post(URL, json={"material_id": new_ulid()})
    foreign = await client.post(
        URL, params={"class_id": world.class_b}, json={"material_id": world.material_b}
    )
    assert foreign.status_code == missing.status_code == 404
    assert strip_request_id(foreign.json()) == strip_request_id(missing.json()) | {"code": 1301}
    short = await client.post(URL, json=payload)
    assert (short.status_code, short.json()["message"]) == (
        409,
        "资料正文不足，请减少题量或更换资料",
    )
    async with base.session_scope() as db:
        material = await db.get(Material, world.material_math)
        assert material is not None
        material.status = "pending"
        await db.commit()
    pending = await client.post(URL, json=payload)
    assert (pending.status_code, pending.json()["message"]) == (409, "资料尚未入库，暂不能自测")
    async with base.session_scope() as db:
        assert await db.scalar(select(func.count()).select_from(QuizAttempt)) == 0


async def test_quiz_unreachable_database(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """QZ-05 实际连接失败映射为 503（02 §3）。"""
    url = make_url(get_settings().DATABASE_URL).set(host="127.0.0.1", port=1)
    engine = create_async_engine(url)
    monkeypatch.setattr(base, "get_engine", lambda: engine)
    base.get_session_factory.cache_clear()
    client.cookies.set("cc_session", "expired-test-session")
    try:
        response = await client.get(f"{URL}/{new_ulid()}")
        assert (response.status_code, response.json()["code"], response.json()["data"]) == (
            503,
            1503,
            None,
        )
    finally:
        base.get_session_factory.cache_clear()
        await engine.dispose()


async def test_quiz_grades_and_locks_submission(
    client: AsyncClient, world: World, lecture: None
) -> None:
    """QZ-06–07 判分、真实出处、恢复与并发提交（04 §4）。"""
    await login(client, "student-a@campus.test")
    created = await client.post(
        URL, json={"material_id": world.material_math, "choice": 1, "blank": 1, "short": 1}
    )
    assert created.status_code == 201, created.text
    quiz = created.json()["data"]
    detail = f"{URL}/{quiz['id']}"
    submission = f"{detail}/submission"
    choice, blank, _ = quiz["questions"]
    choice_answer = next(
        term for term in choice["options"] if choice["prompt"].replace("____", term) in LECTURE
    )
    blank_answer = next(term for term in TERMS if blank["prompt"].replace("____", term) in LECTURE)
    for invalid in (["made-up", blank_answer, "我的总结"], [choice_answer]):
        rejected = await client.put(submission, json={"answers": invalid})
        assert (rejected.status_code, rejected.json()["code"]) == (400, 1001)
    full_width = "".join(chr(ord(letter) + 0xFEE0) for letter in blank_answer.lower())
    answers = [choice_answer, full_width, "我的总结"]
    responses = await asyncio.gather(
        *(client.put(submission, json={"answers": answers}) for _ in range(2))
    )
    assert [response.status_code for response in responses] == [200, 200]
    completed = responses[0].json()["data"]
    assert completed == responses[1].json()["data"] == (await client.get(detail)).json()["data"]
    result = completed["result"]
    assert (result["score"], result["objective_total"]) == (2, 2)
    assert [mark["correct"] for mark in result["marks"]] == [True, True, None]
    assert [mark["reference"] for mark in result["marks"][:2]] == [choice_answer, blank_answer]
    assert all(
        mark["source"]["chunk_index"] == 0 and mark["source"]["excerpt"] in LECTURE
        for mark in result["marks"]
    )
    modified = await client.put(submission, json={"answers": [*answers[:2], "另一段总结"]})
    assert (modified.status_code, modified.json()["code"]) == (409, 1401)


async def test_quiz_is_private_and_follows_material_deletion(
    client: AsyncClient, world: World
) -> None:
    """QZ-08 同班他人、跨班、删除后读取均隐藏（03 §2）。"""
    await login(client, "student-a@campus.test")
    created = await client.post(
        URL, json={"material_id": world.material_math, "choice": 0, "blank": 1, "short": 0}
    )
    assert created.status_code == 201, created.text
    detail = f"{URL}/{created.json()['data']['id']}"
    missing = await client.get(f"{URL}/{new_ulid()}")
    expected = strip_request_id(missing.json())
    assert (missing.status_code, expected["code"]) == (404, 1301)
    for email in ("teacher-a@campus.test", "student-b@campus.test"):
        await login(client, email)
        for response in (
            await client.get(detail),
            await client.put(f"{detail}/submission", json={"answers": ["A"]}),
        ):
            assert (response.status_code, strip_request_id(response.json())) == (404, expected)
    async with base.session_scope() as db:
        material = await db.get(Material, world.material_math)
        assert material is not None
        material.deleted_at = datetime.now(UTC)
        await db.commit()
    await login(client, "student-a@campus.test")
    hidden = await client.get(detail)
    assert (hidden.status_code, strip_request_id(hidden.json())) == (404, expected)
