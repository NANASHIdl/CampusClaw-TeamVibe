"""GET /api/v1/skills：归属与跨班不可见。

规约依据：agent-skills/spec.md SK-05
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.support import World, login, strip_request_id


async def test_sk05_cross_class_and_list_isolation(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-b@campus.test")
    created = await client.post(
        "/api/v1/skills",
        json={"source": "名称：乙班口诀\n适用条件：移项\n启用：是\n\n乙班内部引导规程。"},
    )
    assert created.status_code == 201
    skill_b = created.json()["data"]["id"]

    await login(client, "teacher-a@campus.test")
    missing = await client.get("/api/v1/skills/01HQ0000000000000000000000")
    cross = await client.get(f"/api/v1/skills/{skill_b}")
    assert missing.status_code == cross.status_code == 404
    assert strip_request_id(cross.json()) == strip_request_id(missing.json())

    listed = await client.get("/api/v1/skills")
    ids = {item["id"] for item in listed.json()["data"]}
    assert skill_b not in ids
    assert world.skill_math in ids
