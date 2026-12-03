"""POST /api/v1/classes/join 幂等、隔离与并发用例。

覆盖的 Scenario：
- CR-04 重复/并发加入同一班级保持幂等 200，不写重复成员行（02 §6）
- CR-05 错误入班码返回 404 `1301`，未登录返回 401 `1101`
"""

from __future__ import annotations

import asyncio

import pytest
from app.models import Membership
from app.repositories import base
from app.repositories import classes as classes_repo
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.support import World, login

pytestmark = pytest.mark.asyncio

URL = "/api/v1/classes/join"


async def test_join_requires_auth_and_rejects_unknown_code(
    client: AsyncClient, world: World
) -> None:
    unauthenticated = await client.post(URL, json={"join_code": "BBBB2345"})
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["code"] == 1101

    await login(client, "student-a@campus.test")
    unknown = await client.post(URL, json={"join_code": "NOPE9999"})
    assert unknown.status_code == 404
    assert unknown.json()["code"] == 1301


async def test_join_is_idempotent_under_sequential_and_concurrent_requests(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CR-04：并发两次入班均返回 200，成员表唯一且计数不重复。"""
    await login(client, "student-a@campus.test")

    get_membership = classes_repo.get_membership
    first_lookup_complete = asyncio.Barrier(2)

    async def synchronize_missing_membership(
        session: AsyncSession, class_id: str, user_id: str
    ) -> Membership | None:
        membership = await get_membership(session, class_id, user_id)
        if class_id == world.class_b and user_id == world.student_a and membership is None:
            await first_lookup_complete.wait()
        return membership

    monkeypatch.setattr(classes_repo, "get_membership", synchronize_missing_membership)
    async with asyncio.timeout(10):
        responses = await asyncio.gather(
            *(client.post(URL, json={"join_code": "BBBB2345"}) for _ in range(2))
        )
    assert [response.status_code for response in responses] == [200, 200]
    for response in responses:
        data = response.json()["data"]
        assert data["id"] == world.class_b
        assert data["role"] == "student"
        assert data["join_code"] is None
        assert data["member_count"] == 3

    again = await client.post(URL, json={"join_code": "BBBB2345"})
    assert again.status_code == 200
    assert again.json()["data"]["member_count"] == 3

    async with base.session_scope() as db:
        count = await db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.class_id == world.class_b, Membership.user_id == world.student_a)
        )
        assert count == 1
