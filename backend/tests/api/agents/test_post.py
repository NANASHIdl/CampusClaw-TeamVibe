"""POST /api/v1/agents：创建与绑定。

规约依据：openspec/changes/2026-12-01-assistant-mcp/specs/agent-skills/spec.md AG-01 … AG-05
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.support import World, login, strip_request_id

AGENT_BODY = {"name": "数学助教", "prompt": "只依据本班资料回答。"}


async def test_ag01_create_with_bindings(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    response = await client.post(
        "/api/v1/agents",
        json={
            **AGENT_BODY,
            "skill_ids": [world.skill_math],
            "material_ids": [world.material_math],
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["name"] == "数学助教"
    assert data["enabled"] is True
    assert data["skill_ids"] == [world.skill_math]
    assert data["material_ids"] == [world.material_math]

    detail = await client.get(f"/api/v1/agents/{data['id']}")
    assert detail.status_code == 200
    assert detail.json()["data"]["skill_ids"] == [world.skill_math]


async def test_ag02_student_write_denied(client: AsyncClient, world: World) -> None:
    await login(client, "student-a@campus.test")
    missing = await client.get("/api/v1/agents/01HQ0000000000000000000000")
    assert missing.status_code == 404
    baseline = strip_request_id(missing.json())
    baseline.pop("code")

    created = await client.post("/api/v1/agents", json=AGENT_BODY)
    assert created.status_code == 404
    assert created.json()["code"] == 1202
    denied = strip_request_id(created.json())
    denied.pop("code")
    assert denied == baseline

    updated = await client.put(f"/api/v1/agents/{world.agent_a}", json=AGENT_BODY)
    assert updated.status_code == 404
    assert updated.json()["code"] == 1202


async def test_ag03_length_limits(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    cases = [
        ({**AGENT_BODY, "name": "名" * 65}, "名称"),
        ({**AGENT_BODY, "prompt": "字" * 2001}, "提示词"),
        ({**AGENT_BODY, "name": "   "}, "名称"),
    ]
    for payload, field in cases:
        response = await client.post("/api/v1/agents", json=payload)
        assert response.status_code == 400
        body = response.json()
        assert body["code"] == 1001
        assert field in body["message"]

    listed = await client.get("/api/v1/agents")
    names = [item["name"] for item in listed.json()["data"]]
    assert "名" * 65 not in names


async def test_ag04_cross_class_bindings(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    missing = await client.get("/api/v1/agents/01HQ0000000000000000000000")
    baseline = strip_request_id(missing.json())

    for payload in (
        {**AGENT_BODY, "material_ids": [world.material_b]},
        {**AGENT_BODY, "skill_ids": ["01HQ0000000000000000000001"]},
    ):
        response = await client.post("/api/v1/agents", json=payload)
        assert response.status_code == 404
        assert response.json()["code"] == 1301
        assert strip_request_id(response.json()) == baseline


async def test_ag05_duplicate_name(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    first = await client.post("/api/v1/agents", json=AGENT_BODY)
    assert first.status_code == 201
    second = await client.post("/api/v1/agents", json=AGENT_BODY)
    assert second.status_code == 400
    assert second.json()["code"] == 1001
    assert "同名" in second.json()["message"]

    other = await client.post("/api/v1/agents", json={**AGENT_BODY, "name": "另一个助教"})
    assert other.status_code == 201
    rename = await client.put(f"/api/v1/agents/{other.json()['data']['id']}", json=AGENT_BODY)
    assert rename.status_code == 400
    assert "同名" in rename.json()["message"]
