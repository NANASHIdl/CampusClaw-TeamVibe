"""PUT /api/v1/skills：整体替换。

规约依据：agent-skills/spec.md SK-05（同名冲突）与技能 CRUD 要求
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.api.skills.test_post import make_source
from tests.support import World, login, strip_request_id


async def test_put_replaces_all_fields(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    source = make_source(name="方程引导改", trigger="方程", enabled="否", body="新的规程。")
    response = await client.put(f"/api/v1/skills/{world.skill_math}", json={"source": source})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["name"] == "方程引导改"
    assert data["trigger"] == "方程"
    assert data["enabled"] is False
    assert data["description"] == "新的规程。"
    assert data["source"] == source


async def test_put_name_conflict_and_cross_class(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    conflict = await client.put(
        f"/api/v1/skills/{world.skill_math}",
        json={"source": make_source(name="语文解题引导")},
    )
    assert conflict.status_code == 400
    assert "同名" in conflict.json()["message"]

    missing = await client.get("/api/v1/skills/01HQ0000000000000000000000")
    cross = await client.put(
        "/api/v1/skills/01HQ0000000000000000000001", json={"source": make_source()}
    )
    assert cross.status_code == 404
    assert strip_request_id(cross.json()) == strip_request_id(missing.json())
