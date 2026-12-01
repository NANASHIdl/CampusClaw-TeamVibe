"""PUT /api/v1/agents：整体替换与绑定即时生效。

规约依据：agent-skills/spec.md AG-09（配置部分；路由生效在 assistant-stream 用例验证）
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.support import World, login, strip_request_id


async def test_put_replaces_bindings_and_enabled(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    response = await client.put(
        f"/api/v1/agents/{world.agent_a}",
        json={
            "name": "甲班助教",
            "prompt": "",
            "enabled": False,
            "skill_ids": [world.skill_chinese],
            "material_ids": [world.material_chinese],
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["enabled"] is False
    assert data["prompt"] == ""
    assert data["skill_ids"] == [world.skill_chinese]
    assert data["material_ids"] == [world.material_chinese]


async def test_put_cross_class_is_not_found(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    missing = await client.get("/api/v1/agents/01HQ0000000000000000000000")
    response = await client.put(
        f"/api/v1/agents/{world.agent_b}", json={"name": "改名", "prompt": ""}
    )
    assert response.status_code == 404
    assert strip_request_id(response.json()) == strip_request_id(missing.json())
