"""POST /api/v1/sessions：建会话与智能体选择。

规约依据：assistant-stream/spec.md CV-01 / CV-02 / CV-03
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.support import World, login, strip_request_id


async def test_cv01_create_session(client: AsyncClient, world: World) -> None:
    await login(client, "student-a@campus.test")
    response = await client.post("/api/v1/sessions", json={"agent_id": world.agent_a})
    assert response.status_code == 201
    body = response.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["agent_id"] == world.agent_a
    assert data["title"] == "新会话"
    assert data["id"] and data["created_at"]


async def test_cv02_bad_agent_indistinguishable_from_missing(
    client: AsyncClient, world: World
) -> None:
    await login(client, "teacher-a@campus.test")
    disabled = await client.post(
        "/api/v1/agents", json={"name": "停用助教", "prompt": "", "enabled": False}
    )
    disabled_id = disabled.json()["data"]["id"]

    await login(client, "student-a@campus.test")
    missing = "01HQ0000000000000000000000"
    bodies = []
    for agent_id in (world.agent_b, disabled_id, missing):
        response = await client.post("/api/v1/sessions", json={"agent_id": agent_id})
        assert response.status_code == 404
        body = response.json()
        assert body["code"] == 1301
        bodies.append(strip_request_id(body))
    assert bodies[0] == bodies[1] == bodies[2]


async def test_cv03_no_enabled_agent_in_class(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    response = await client.put(
        f"/api/v1/agents/{world.agent_a}",
        json={"name": "甲班助教", "prompt": "", "enabled": False},
    )
    assert response.status_code == 200

    await login(client, "student-a@campus.test")
    response = await client.post("/api/v1/sessions", json={})
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 1001
    assert "暂无可用智能体" in body["message"]

    listing = await client.get("/api/v1/sessions")
    assert listing.json()["data"] == []


async def test_cv03_enabled_agents_require_explicit_selection(
    client: AsyncClient, world: World
) -> None:
    """CV-03 本班有可用智能体时，缺少选择返回 400。"""
    await login(client, "student-a@campus.test")
    response = await client.post("/api/v1/sessions", json={})
    assert response.status_code == 400
    assert response.json()["message"] == "请选择智能体"
