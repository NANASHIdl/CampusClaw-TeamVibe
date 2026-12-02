"""POST /api/v1/skills：source 解析与落库。

规约依据：agent-skills/spec.md SK-01 … SK-05
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.support import World, login


def make_source(
    *,
    name: str = "方程引导",
    trigger: str = "方程,去括号",
    subject: str = "数学",
    tools: str = "knowledge_search",
    enabled: str = "是",
    body: str = "只引导不给最终答案。",
) -> str:
    return (
        f"名称：{name}\n适用条件：{trigger}\n资料：{subject}\n"
        f"工具：{tools}\n启用：{enabled}\n\n{body}"
    )


async def test_sk01_parse_success(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    source = make_source()
    response = await client.post("/api/v1/skills", json={"source": source})
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["name"] == "方程引导"
    assert data["trigger"] == "方程,去括号"
    assert data["subject"] == "数学"
    assert data["tools"] == ["knowledge_search"]
    assert data["description"] == "只引导不给最终答案。"
    assert data["source"] == source
    assert data["enabled"] is True
    assert data["seed_key"] is None


async def test_sk02_invalid_files(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    cases = [
        ("适用条件：方程\n启用：是\n\n正文。", "名称"),
        ("名称：甲\n名称：乙\n适用条件：方程\n启用：是\n\n正文。", "重复"),
        ("名称：甲方\n适用条件：方程\n颜色：红\n启用：是\n\n正文。", "未定义"),
        ("名称：甲方\n适用条件：方程\n启用：是\n\n", "正文"),
    ]
    for source, hint in cases:
        response = await client.post("/api/v1/skills", json={"source": source})
        assert response.status_code == 400
        body = response.json()
        assert body["code"] == 1001
        assert hint in body["message"]


async def test_sk03_overlong(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    cases = [
        (make_source(body="字" * 8001), "8000"),
        (make_source(name="名" * 33), "32"),
        (make_source(trigger="词" * 121), "120"),
        (make_source(body="字" * 2001), "2000"),
    ]
    for source, limit in cases:
        response = await client.post("/api/v1/skills", json={"source": source})
        assert response.status_code == 400
        body = response.json()
        assert body["code"] == 1001
        assert limit in body["message"]


async def test_sk04_invalid_tools(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    for tools in ("web_search", ""):
        response = await client.post("/api/v1/skills", json={"source": make_source(tools=tools)})
        assert response.status_code == 400
        body = response.json()
        assert body["code"] == 1001
        assert "knowledge_search" in body["message"]


async def test_sk05_duplicate_name(client: AsyncClient, world: World) -> None:
    await login(client, "teacher-a@campus.test")
    response = await client.post(
        "/api/v1/skills", json={"source": make_source(name="数学解题引导")}
    )
    assert response.status_code == 400
    assert response.json()["code"] == 1001
    assert "同名" in response.json()["message"]
