"""GET /api/v1/sessions：列表隔离、单读归属与消息回放。

规约依据：assistant-stream/spec.md CV-05；AGENTS.md §1.1（1201/1301 同体异码）
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.support import World, login, strip_request_id


async def _create_session(client: AsyncClient, agent_id: str) -> str:
    response = await client.post("/api/v1/sessions", json={"agent_id": agent_id})
    assert response.status_code == 201
    return str(response.json()["data"]["id"])


async def test_cv05_other_and_cross_class_indistinguishable(
    client: AsyncClient, world: World
) -> None:
    await login(client, "teacher-a@campus.test")
    teacher_session = await _create_session(client, world.agent_a)

    await login(client, "student-b@campus.test")
    cross_session = await _create_session(client, world.agent_b)

    await login(client, "student-a@campus.test")
    missing = "01HQ0000000000000000000000"
    results = []
    for session_id in (teacher_session, cross_session, missing):
        response = await client.get(f"/api/v1/sessions/{session_id}")
        assert response.status_code == 404
        results.append(response.json())

    assert results[0]["code"] == 1201
    assert results[1]["code"] == 1201
    assert results[2]["code"] == 1301
    stripped = [
        {k: v for k, v in strip_request_id(body).items() if k != "code"} for body in results
    ]
    assert stripped[0] == stripped[1] == stripped[2]


async def test_list_only_own_sessions(client: AsyncClient, world: World) -> None:
    await login(client, "student-a@campus.test")
    mine = await _create_session(client, world.agent_a)

    await login(client, "teacher-a@campus.test")
    await _create_session(client, world.agent_a)

    await login(client, "student-a@campus.test")
    listing = await client.get("/api/v1/sessions")
    assert listing.status_code == 200
    ids = [item["id"] for item in listing.json()["data"]]
    assert ids == [mine]


async def test_read_replays_messages(client: AsyncClient, world: World) -> None:
    from app.core.ids import new_ulid
    from app.models import Message
    from app.repositories.base import session_scope

    await login(client, "student-a@campus.test")
    session_id = await _create_session(client, world.agent_a)
    async with session_scope() as session:
        session.add(Message(id=new_ulid(), session_id=session_id, role="user", content="第一问"))
        session.add(
            Message(
                id=new_ulid(),
                session_id=session_id,
                role="assistant",
                content="第一答",
                citations_json='[{"n":1}]',
                skill_name="数学解题引导",
                prompt_version=1,
            )
        )
        await session.commit()

    response = await client.get(f"/api/v1/sessions/{session_id}")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["id"] == session_id
    messages = data["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["citations"] == [{"n": 1}]
    assert messages[1]["skill_name"] == "数学解题引导"
    assert messages[0]["citations"] == []


async def test_unauthenticated_returns_401(client: AsyncClient) -> None:
    response = await client.get("/api/v1/sessions")
    assert response.status_code == 401
    assert response.json()["code"] == 1101
