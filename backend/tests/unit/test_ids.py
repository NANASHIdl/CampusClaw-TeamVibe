"""ULID：格式合法、同毫秒单调递增（消息回放按 id 排序的前提）。"""

from __future__ import annotations

from itertools import pairwise

from app.core.ids import is_valid_ulid, new_ulid, ulid_to_timestamp_ms


def test_ulid_format_and_timestamp() -> None:
    value = new_ulid()
    assert is_valid_ulid(value)
    assert ulid_to_timestamp_ms(value) > 0


def test_ulids_strictly_increasing_within_same_millisecond() -> None:
    values = [new_ulid() for _ in range(2000)]
    assert all(a < b for a, b in pairwise(values))
    assert len(set(values)) == len(values)
