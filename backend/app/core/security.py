"""口令与会话令牌的密码学原语。

规范依据：
- docs/specs/03-安全开发规范.md §5 §10（bcrypt cost=12、令牌只放 HttpOnly Cookie、库中不存原值）
- openspec/.../specs/identity/spec.md ID-01 / ID-02

只做"怎么算"，不做判断——判断在 services/auth.py。这样本文件可以纯函数测试。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from typing import Any

import bcrypt

# 03 §10：cost=12。写死在这里而不是配置里，避免"某台机器调低一点先跑起来"
BCRYPT_ROUNDS = 12
# bcrypt 的硬上限是 72 字节，超出部分会被静默截断；入参校验在 schemas/ 已限到 72 字符
MAX_PASSWORD_BYTES = 72


def hash_password(password: str) -> str:
    """返回 `$2b$12$...`，长度 60。"""
    raw = password.encode("utf-8")[:MAX_PASSWORD_BYTES]
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """比对口令。哈希格式非法时返回 False，而不是抛异常把 500 暴露出去。"""
    raw = password.encode("utf-8")[:MAX_PASSWORD_BYTES]
    try:
        return bcrypt.checkpw(raw, password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def new_session_token() -> str:
    """会话令牌原值。只下发到 Cookie，库中存它的 SHA-256。"""
    return secrets.token_urlsafe(48)


def hash_session_token(token: str) -> str:
    """令牌的 SHA-256 十六进制串（64 字符）。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    return hmac.compare_digest(left, right)


def new_join_code(length: int = 8) -> str:
    """入班码：去掉容易看错的 0/O/1/I，只用不易混淆的字符集。"""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


# ---- Bearer JWT（HS256，第 5 课双凭据）----
# 不新增依赖：签发/校验用标准库手写。payload 只放 sub/jti/iat/exp，
# 角色与班级一律由服务端按 sub 查行，令牌里不写（课件与仓库硬约束的共同要求）。


@dataclass(frozen=True, slots=True)
class BearerClaims:
    sub: str
    jti: str
    exp: int


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(part: str) -> bytes:
    padding = "=" * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + padding)


def issue_bearer_token(user_id: str, jti: str, secret: str, ttl_seconds: int) -> str:
    """签发 HS256 令牌。jti 即 auth_sessions 行编号，删行即吊销。"""
    now = int(time.time())
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps({"sub": user_id, "jti": jti, "iat": now, "exp": now + ttl_seconds}).encode(
            "utf-8"
        )
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = _b64url_encode(
        hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    )
    return f"{header}.{payload}.{signature}"


def verify_bearer_token(token: str, secret: str) -> BearerClaims | None:
    """校验签名/算法/必备声明/有效期。任何一项不满足返回 None（由上层转 401）。"""
    parts = token.split(".")
    if len(parts) != 3 or any(not part for part in parts):
        return None
    header_b64, payload_b64, signature_b64 = parts
    try:
        header: Any = json.loads(_b64url_decode(header_b64))
        payload: Any = json.loads(_b64url_decode(payload_b64))
        signature = _b64url_decode(signature_b64)
    except (ValueError, TypeError):
        return None
    if not isinstance(header, dict) or header.get("alg") != "HS256":
        return None
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        return None
    if not isinstance(payload, dict):
        return None
    sub = payload.get("sub")
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not isinstance(sub, str) or not sub or not isinstance(jti, str) or not jti:
        return None
    if not isinstance(exp, int) or isinstance(exp, bool) or exp <= int(time.time()):
        return None
    return BearerClaims(sub=sub, jti=jti, exp=exp)
