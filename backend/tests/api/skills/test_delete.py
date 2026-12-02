"""DELETE /api/v1/skills：删除清绑定、重复删除 404。

规约依据：agent-skills/spec.md SK-06
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.support import World, login, strip_request_id


async def test_sk06_delete_clears_bindings(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    before = await client.get(f"/api/v1/agents/{world.agent_a}")
    assert world.skill_math in before.json()["data"]["skill_ids"]

    deleted = await client.delete(f"/api/v1/skills/{world.skill_math}")
    assert deleted.status_code == 200
    assert deleted.json()["code"] == 0

    after = await client.get(f"/api/v1/agents/{world.agent_a}")
    assert world.skill_math not in after.json()["data"]["skill_ids"]

    again = await client.delete(f"/api/v1/skills/{world.skill_math}")
    assert again.status_code == 404
    assert again.json()["code"] == 1301
    missing = await client.delete("/api/v1/skills/01HQ0000000000000000000000")
    assert strip_request_id(again.json()) == strip_request_id(missing.json())
