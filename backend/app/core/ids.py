"""ULID 生成与校验。

26 位 Crockford Base32：前 10 位是 48 位毫秒时间戳，后 16 位是 80 位随机数。
时间戳在前使 ULID 可按创建顺序排序，适合做数据库主键与 request_id。

不引入第三方依赖：实现只有 30 行，加依赖的成本高于收益（见 AGENTS.md §6.3）。
"""

from __future__ import annotations

import os
import time
from typing import TypeGuard

# Crockford Base32：去掉 I / L / O / U，避免与 1 / 0 混淆
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_ALPHABET_SET = frozenset(_ALPHABET)
_ULID_LENGTH = 26
_TIME_MASK = (1 << 48) - 1

_last_ms = -1
_last_random = 0


def new_ulid() -> str:
    """生成一个新的 26 位大写 ULID。

    同一毫秒内单调递增（ULID 规范的 monotonic entropy）：消息回放按 id 排序，
    同毫秒随机熵会让先写的行排到后面，故同毫秒沿用上次熵值 +1。
    """
    global _last_ms, _last_random
    timestamp = int(time.time() * 1000) & _TIME_MASK
    if timestamp == _last_ms:
        _last_random += 1
    else:
        _last_ms = timestamp
        _last_random = int.from_bytes(os.urandom(10), "big")
    value = (timestamp << 80) | _last_random

    chars: list[str] = []
    for _ in range(_ULID_LENGTH):
        chars.append(_ALPHABET[value & 0x1F])
        value >>= 5
    return "".join(reversed(chars))


def is_valid_ulid(value: str | None) -> TypeGuard[str]:
    """校验是否为合法的 26 位 ULID；用于判断请求头里的 X-Request-ID 能否继承。

    返回 TypeGuard[str] 而不是 bool：调用方 `incoming if is_valid_ulid(incoming) else ...`
    这样写时 mypy 才能把 `incoming` 收窄成 str，否则后续赋值给响应头会报 str | None。
    """
    return (
        isinstance(value, str)
        and len(value) == _ULID_LENGTH
        and all(char in _ALPHABET_SET for char in value)
    )


def ulid_to_timestamp_ms(value: str) -> int:
    """从 ULID 解出毫秒时间戳；格式非法时抛 ValueError。"""
    if not is_valid_ulid(value):
        raise ValueError(f"not a ulid: {value!r}")

    timestamp = 0
    for char in value[:10]:
        timestamp = (timestamp << 5) | _ALPHABET.index(char)
    return timestamp


def ulid_to_uuid(value: str) -> str:
    """把 ULID 的 128 位原样转成 UUID 的规范字符串。

    为什么需要：Qdrant 的点 ID 只接受无符号整数或 UUID，不认 26 位 ULID 字符串。
    这里做的是**同值换写法**——16 个字节一个不改，只是换成带连字符的 UUID 表示，
    因此 `chunks.id`（ULID）与向量点 ID（UUID）仍然是同一个 128 位值，可逆、无碰撞。
    切片表里的 `vector_id` 存的就是这个字符串。
    """
    if not is_valid_ulid(value):
        raise ValueError(f"not a ulid: {value!r}")

    number = 0
    for char in value:
        number = (number << 5) | _ALPHABET.index(char)
    # ULID 26 字符 = 130 位，最高两位恒为 0；取低 128 位即原始 16 字节
    raw = (number & ((1 << 128) - 1)).to_bytes(16, "big")

    from uuid import UUID

    return str(UUID(bytes=raw))
