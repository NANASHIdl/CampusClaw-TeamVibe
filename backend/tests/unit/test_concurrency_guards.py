"""并发兜底逻辑单元测试：入班唯一键冲突、资料原子抢占、登录失败计数并发。

覆盖 02 §6（不靠「先查再插」、条件更新防重复处理）与 ID-04 并发计数不丢锁。
纯内存替身执行，不依赖外部数据库。
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.core.ids import new_ulid
from app.models import LoginAttempt, Membership
from app.services import auth as auth_service
from app.services import classroom as classroom_service
from app.services import ingest as ingest_service
from app.services.auth import Principal
from sqlalchemy.exc import IntegrityError


def _principal(user_id: str, class_id: str) -> Principal:
    return Principal(
        user_id=user_id,
        display_name="甲班学生",
        class_id=class_id,
        role="student",
        classes=((class_id, "甲班", "student"),),
    )


@pytest.mark.asyncio
async def test_join_class_handles_concurrent_unique_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CR-04：并发两次入班撞唯一索引时回滚并幂等返回 200 视图，不抛 500。"""
    room = SimpleNamespace(id=new_ulid(), name="乙班", join_code="BBBB2345")
    existing = Membership(id=new_ulid(), class_id=room.id, user_id="u1", role="student")

    get_membership = AsyncMock(side_effect=[None, existing])
    monkeypatch.setattr(
        "app.services.classroom.classes_repo.get_class_by_join_code",
        AsyncMock(return_value=room),
    )
    monkeypatch.setattr(
        "app.services.classroom.classes_repo.get_membership",
        get_membership,
    )
    monkeypatch.setattr(
        "app.services.classroom.classes_repo.count_members",
        AsyncMock(return_value=3),
    )

    session = SimpleNamespace(
        add=lambda _obj: None,
        commit=AsyncMock(side_effect=IntegrityError("INSERT", {}, Exception("duplicate"))),
        rollback=AsyncMock(),
        refresh=AsyncMock(),
    )

    view = await classroom_service.join_class(
        session,  # type: ignore[arg-type]
        _principal("u1", "c1"),
        "BBBB2345",
    )

    assert session.rollback.await_count == 1
    session.refresh.assert_awaited_once_with(room)
    assert get_membership.await_count == 2
    assert view.id == room.id
    assert view.role == "student"
    assert view.member_count == 3
    assert view.join_code is None


@pytest.mark.asyncio
async def test_ingest_exits_when_claim_processing_loses_race(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MT-07：并发抢占同一份资料失败时立即退出，不重复切分或写向量。"""
    material = SimpleNamespace(status="pending", stored_filename="x.md")
    session = SimpleNamespace(commit=AsyncMock())

    class _Scope:
        async def __aenter__(self) -> object:
            return session

        async def __aexit__(self, *_args: object) -> None:
            return None

    read_called = False

    def _fail_if_read(*_args: object, **_kwargs: object) -> str:
        nonlocal read_called
        read_called = True
        return "unexpected"

    monkeypatch.setattr(ingest_service, "session_scope", lambda: _Scope())
    monkeypatch.setattr(
        "app.services.ingest.materials_repo.get_in_class",
        AsyncMock(return_value=material),
    )
    monkeypatch.setattr(
        "app.services.ingest.materials_repo.claim_processing",
        AsyncMock(return_value=False),
    )
    monkeypatch.setattr(ingest_service, "read_text_file", _fail_if_read)

    await ingest_service.process_material("m1", "c1")

    assert read_called is False
    assert session.commit.await_count == 0


@pytest.mark.asyncio
async def test_record_failure_handles_concurrent_first_attempt_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ID-04：首次失败并发撞唯一索引时回滚并锁行累加计数，确保达到阈值能锁定。"""
    locked = LoginAttempt(
        id=new_ulid(), email="s@campus.test", ip="127.0.0.1", fail_count=4, locked_until=None
    )
    monkeypatch.setattr(
        "app.services.auth.auth_repo.get_attempt",
        AsyncMock(return_value=locked),
    )

    session = SimpleNamespace(
        add=lambda _obj: None,
        commit=AsyncMock(side_effect=[IntegrityError("INSERT", {}, Exception("duplicate")), None]),
        rollback=AsyncMock(),
    )

    await auth_service._record_failure(
        session,  # type: ignore[arg-type]
        None,
        "s@campus.test",
        "127.0.0.1",
    )

    assert session.rollback.await_count == 1
    assert session.commit.await_count == 2
    assert locked.fail_count == 5
    assert locked.locked_until is not None
