"""POST /api/v1/auth/login 与 /auth/logout：双凭据场景。

规约依据：openspec/changes/2026-12-01-assistant-mcp/specs/identity/spec.md ID-20 … ID-26
"""

from __future__ import annotations

import base64
import json

import pytest
from app.core.config import get_settings
from app.core.security import issue_bearer_token
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import DBAPIError

from tests.support import TEST_PASSWORD, World, login


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _strip_request_id(body: dict[str, object]) -> dict[str, object]:
    return {k: v for k, v in body.items() if k != "request_id"}


async def test_id20_login_issues_cookie_and_bearer(client: AsyncClient, world: World) -> None:
    data = await login(client, "student-a@campus.test", bearer=True)
    token = str(data["access_token"])
    assert len(token.split(".")) == 3
    assert data["expires_in"] == 86400
    assert "cc_session" in client.cookies

    # 全新客户端只带 Bearer（不带 Cookie）也能通过
    from app.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    ) as bearer_client:
        me = await bearer_client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["data"]["class_id"] == world.class_a


async def test_id21_invalid_bearer_forms(client: AsyncClient, world: World) -> None:
    data = await login(client, "student-a@campus.test", bearer=True)
    good = str(data["access_token"])
    header_b64, payload_b64, _sig = good.split(".")

    # 1) 签名被篡改
    tampered = f"{header_b64}.{payload_b64}.{'A' * 43}"
    # 2) 算法非 HS256
    wrong_alg = _b64(json.dumps({"alg": "HS512", "typ": "JWT"}).encode()) + f".{payload_b64}.x"
    # 3) 缺 jti 声明
    payload = json.loads(base64.urlsafe_b64decode(payload_b64 + "=="))
    del payload["jti"]
    missing_claim = f"{header_b64}.{_b64(json.dumps(payload).encode())}.x"

    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as clean:
        baseline = await clean.get("/api/v1/me")
        assert baseline.status_code == 401
        for bad in (tampered, wrong_alg, missing_claim):
            response = await clean.get("/api/v1/me", headers={"Authorization": f"Bearer {bad}"})
            assert response.status_code == 401
            body = response.json()
            assert body["code"] == 1101
            assert body["data"] is None
            assert _strip_request_id(body) == _strip_request_id(baseline.json())


async def test_id22_expired_bearer(client: AsyncClient, world: World) -> None:
    expired = issue_bearer_token(world.student_a, "01HQ0000000000000000000000", "t" * 40, -10)
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as clean:
        response = await clean.get("/api/v1/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
    assert response.json()["code"] == 1101


async def test_id23_logout_revokes_both(client: AsyncClient, world: World) -> None:
    data = await login(client, "student-a@campus.test", bearer=True)
    token = str(data["access_token"])

    logout = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout.status_code == 200

    via_bearer = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert via_bearer.status_code == 401
    # Cookie 也随会话行删除而失效（client 仍带着登录时的 Cookie）
    via_cookie = await client.get("/api/v1/me")
    assert via_cookie.status_code == 401


async def test_id25_db_unreachable_bearer(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = await login(client, "student-a@campus.test", bearer=True)
    token = str(data["access_token"])

    async def _down(*args: object, **kwargs: object) -> None:
        raise DBAPIError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr("app.core.deps.resolve_principal_bearer", _down)
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as clean:
        response = await clean.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503
    assert response.json()["code"] == 1503
    assert response.json()["message"] == "服务暂时不可用，请稍后再试"


async def test_login_wrong_password_still_401(client: AsyncClient, world: World) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"email": "student-a@campus.test", "password": "WrongPass!123"}
    )
    assert response.status_code == 401
    assert response.json()["message"] == "邮箱或口令不正确"


async def test_login_locks_at_first_failure_when_configured(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ID-04：阈值为 1 时，首次失败就锁定（03 §10）。"""
    monkeypatch.setattr(get_settings(), "LOGIN_MAX_FAILS", 1)
    url = "/api/v1/auth/login"
    email = "student-a@campus.test"

    first = await client.post(url, json={"email": email, "password": "WrongPass!123"})
    assert first.status_code == 401
    assert first.json()["code"] == 1101

    blocked = await client.post(url, json={"email": email, "password": TEST_PASSWORD})
    assert blocked.status_code == 429
    assert blocked.json()["code"] == 1601
    assert "cc_session" not in blocked.cookies


async def test_browser_login_uses_cookie(client: AsyncClient, world: World) -> None:
    """ID-02 / ID-20 浏览器响应体不含凭据。"""
    data = await login(client, "student-a@campus.test")
    assert "access_token" not in data
    assert "cc_session" in client.cookies
    response = await client.post(
        "/api/v1/auth/login",
        headers={"X-Auth-Mode": "bearer", "Sec-Fetch-Mode": "cors"},
        json={"email": "student-a@campus.test", "password": TEST_PASSWORD},
    )
    assert response.status_code == 400
    assert response.json()["data"] is None


async def test_id13_cookie_expires_before_bearer(
    client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ID-13 双凭据的服务端时效分别校验。"""
    from datetime import timedelta

    from app.services import auth

    start = auth._now()
    data = await login(client, "student-a@campus.test", bearer=True)
    monkeypatch.setattr(auth, "_now", lambda: start + timedelta(hours=13))
    assert (await client.get("/api/v1/me")).status_code == 401
    client.cookies.clear()
    response = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert response.status_code == 200
    assert response.json()["data"]["class_id"] == world.class_a
