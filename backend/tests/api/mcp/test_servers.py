"""MCP 服务器登记/列表/修改/删除的准入与隔离。

规约依据：mcp-tools/spec.md MC-01 / MC-02 / MC-03 / MC-07
"""

from __future__ import annotations

import pytest
from app.core.config import McpCredential, get_settings
from app.models import McpServer
from app.repositories.base import session_scope
from httpx import AsyncClient
from pydantic import SecretStr

from tests.support import TEST_MCP_TOKEN, World, login, strip_request_id

SERVER_BODY = {
    "name": "campus-tools",
    "base_url": "http://mcp-demo:8090",
    "credential_ref": "campus_demo",
}


@pytest.fixture(autouse=True)
def credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    demo = McpCredential(base_url=SERVER_BODY["base_url"], token=SecretStr(TEST_MCP_TOKEN))
    monkeypatch.setattr(get_settings(), "MCP_CREDENTIALS_JSON", {"campus_demo": demo})


async def test_mc01_register_and_token_never_returned(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    response = await client.post("/api/v1/mcp/servers", json=SERVER_BODY)
    assert response.status_code == 201
    assert "campus_demo" not in response.text
    data = response.json()["data"]
    assert data["name"] == "campus-tools"
    assert data["connected"] is False
    assert data["has_auth"] is True
    assert data["tool_count"] == 0
    assert "credential_ref" not in data
    assert TEST_MCP_TOKEN not in response.text
    async with session_scope() as db:
        server = await db.get(McpServer, data["id"])
        assert server is not None
        assert server.credential_ref == "campus_demo"
        assert "auth_token" not in McpServer.__table__.columns

    listed = await client.get("/api/v1/mcp/servers")
    assert listed.status_code == 200
    assert "campus_demo" not in listed.text
    items = listed.json()["data"]
    assert [item["id"] for item in items] == [data["id"]]
    assert items[0]["has_auth"] is True


async def test_mc02_student_gets_1202_on_every_admin_route(
    client: AsyncClient, world: World
) -> None:
    await login(client, "teacher-a@campus.test")
    created = await client.post("/api/v1/mcp/servers", json=SERVER_BODY)
    server_id = created.json()["data"]["id"]

    await login(client, "student-a@campus.test")
    missing = await client.get("/api/v1/mcp/servers/01HQ0000000000000000000000")
    baseline = strip_request_id(missing.json())
    baseline.pop("code")

    calls = [
        client.get("/api/v1/mcp/servers"),
        client.post("/api/v1/mcp/servers", json=SERVER_BODY),
        client.get(f"/api/v1/mcp/servers/{server_id}"),
        client.put(f"/api/v1/mcp/servers/{server_id}", json=SERVER_BODY),
        client.delete(f"/api/v1/mcp/servers/{server_id}"),
        client.post(f"/api/v1/mcp/servers/{server_id}/connect"),
        client.post(f"/api/v1/mcp/servers/{server_id}/disconnect"),
        client.get(f"/api/v1/mcp/servers/{server_id}/tools"),
    ]
    for call in calls:
        response = await call
        assert response.status_code == 404
        body = response.json()
        assert body["code"] == 1202
        comparable = strip_request_id(body)
        comparable.pop("code")
        assert comparable == baseline


async def test_mc03_duplicate_name_rejected(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    first = await client.post("/api/v1/mcp/servers", json=SERVER_BODY)
    assert first.status_code == 201
    second = await client.post("/api/v1/mcp/servers", json=SERVER_BODY)
    assert second.status_code == 400
    body = second.json()
    assert body["code"] == 1001
    assert "同名" in body["message"]
    listed = await client.get("/api/v1/mcp/servers")
    assert len(listed.json()["data"]) == 1


async def test_mc07_cross_class_indistinguishable_from_missing(
    client: AsyncClient, world: World
) -> None:
    await login(client, "teacher-b@campus.test")
    created = await client.post("/api/v1/mcp/servers", json=SERVER_BODY)
    foreign_id = created.json()["data"]["id"]

    await login(client, "teacher-a@campus.test")
    missing = "01HQ0000000000000000000000"
    for server_id in (foreign_id, missing):
        bodies = []
        for response in (
            await client.get(f"/api/v1/mcp/servers/{server_id}"),
            await client.put(f"/api/v1/mcp/servers/{server_id}", json=SERVER_BODY),
            await client.delete(f"/api/v1/mcp/servers/{server_id}"),
        ):
            assert response.status_code == 404
            bodies.append(strip_request_id(response.json()))
        assert bodies[0] == bodies[1] == bodies[2]
        assert bodies[0]["code"] == 1301


async def test_bad_name_and_url_rejected(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    bad_name = await client.post(
        "/api/v1/mcp/servers", json={**SERVER_BODY, "name": "Campus_Tools"}
    )
    assert bad_name.status_code == 400
    assert "campus-tools" in bad_name.json()["message"]
    bad_url = await client.post(
        "/api/v1/mcp/servers", json={**SERVER_BODY, "base_url": "ftp://mcp-demo"}
    )
    assert bad_url.status_code == 400
    assert "http" in bad_url.json()["message"]


async def test_mc01_credential_cannot_be_sent_to_another_host(
    client: AsyncClient, world: World
) -> None:
    await login(client, "teacher-a@campus.test")
    response = await client.post(
        "/api/v1/mcp/servers", json={**SERVER_BODY, "base_url": "https://mcp.example.org"}
    )
    assert response.status_code == 400
    assert (await client.get("/api/v1/mcp/servers")).json()["data"] == []
