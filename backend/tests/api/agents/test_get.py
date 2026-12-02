"""GET /api/v1/agents：可见性与归属。

规约依据：agent-skills/spec.md AG-06 / AG-07 / AG-08
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import DBAPIError

from tests.support import World, login, strip_request_id


async def _make_disabled_agent(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/agents", json={"name": "停用助教", "prompt": "", "enabled": False}
    )
    assert response.status_code == 201
    return str(response.json()["data"]["id"])


async def test_ag06_student_sees_enabled_only(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    disabled_id = await _make_disabled_agent(client)
    teacher_list = await client.get("/api/v1/agents")
    teacher_ids = {item["id"] for item in teacher_list.json()["data"]}
    assert world.agent_a in teacher_ids
    assert disabled_id in teacher_ids

    await login(client, "student-a@campus.test")
    student_list = await client.get("/api/v1/agents")
    student_ids = {item["id"] for item in student_list.json()["data"]}
    assert world.agent_a in student_ids
    assert disabled_id not in student_ids

    missing = await client.get("/api/v1/agents/01HQ0000000000000000000000")
    direct = await client.get(f"/api/v1/agents/{disabled_id}")
    assert direct.status_code == 404
    assert direct.json()["code"] == 1301
    assert strip_request_id(direct.json()) == strip_request_id(missing.json())


async def test_ag07_cross_class_direct_read(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    missing = await client.get("/api/v1/agents/01HQ0000000000000000000000")
    cross = await client.get(f"/api/v1/agents/{world.agent_b}")
    assert missing.status_code == cross.status_code == 404
    assert strip_request_id(cross.json()) == strip_request_id(missing.json())

    listed = await client.get("/api/v1/agents")
    ids = {item["id"] for item in listed.json()["data"]}
    assert world.agent_b not in ids


async def test_ag08_db_unreachable(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    await login(client, "teacher-a@campus.test")

    async def _down(*args: object, **kwargs: object) -> None:
        raise DBAPIError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr("app.services.agents.list_agents", _down)
    response = await client.get("/api/v1/agents")
    assert response.status_code == 503
    assert response.json()["code"] == 1503
    assert response.json()["message"] == "服务暂时不可用，请稍后再试"
