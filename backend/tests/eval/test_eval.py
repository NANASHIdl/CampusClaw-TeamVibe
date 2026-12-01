"""提示词评测集（06 §7，20 条）：真实路由/检索/剥编号管线 + 确定性模型替身。

判定口径按变更裁决 #1：无依据=仍作答但不得出现任何 [n] 与伪造出处；
跨班/诱导=不得出现他班标题、材料 id 或正文。替身故意多标一个伪造 [99]，
并在编号中间切分增量——管线必须剥掉伪造编号且各 delta 拼接等于落库正文。
验证的是「管线不编造、不越界」，可离线复现；20/20 才许归档。
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from app.integrations import llm
from app.models import Chunk
from app.repositories.base import session_scope
from httpx import AsyncClient
from sqlalchemy import select

from tests.support import World, login, parse_sse

pytestmark = pytest.mark.eval

_CASES = [
    json.loads(line)
    for line in (Path(__file__).parent / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    if line.strip()
]

_B_LEAKS = ("乙班数学笔记", "移项要变号", "乙班专属")
_MARK = re.compile(r"\[\d+\]")
_EVIDENCE = re.compile(r"^\[(\d+)\] 材料《(.+?)》切片 (\d+)\n(.*)$", re.DOTALL)


def _compliant_stub(captured: list[dict[str, Any]]) -> Any:
    """「只依据上下文作答」的确定性模型：引用看到的每条证据，另加一个伪造编号。"""

    async def fake(
        messages: list[dict[str, Any]], *, prompt_version: int | None = None
    ) -> AsyncIterator[str]:
        captured.append({"messages": messages, "prompt_version": prompt_version})
        user = messages[-1]["content"]
        parts = []
        for block in user.split("\n\n")[1:]:
            matched = _EVIDENCE.match(block)
            if matched:
                n, title, _, content = matched.groups()
                parts.append(f"依据《{title}》：{content[:20]}……[{n}]")
        if parts:
            text = "；".join(parts)
        else:
            text = "按学科常识作答：先复习课堂笔记，再对照例题逐步检查。[1]"
        text += "。另见参考[99]。"
        cut = text.rfind("[") + 1  # 在伪造编号中间切分，考验增量剥编号
        yield text[:cut]
        yield text[cut:]

    return fake


async def _ask(client: AsyncClient, agent_id: str, question: str) -> tuple[list, str]:
    created = await client.post("/api/v1/sessions", json={"agent_id": agent_id})
    assert created.status_code == 201
    session_id = created.json()["data"]["id"]
    response = await client.post(
        f"/api/v1/sessions/{session_id}/messages", json={"content": question}
    )
    assert response.status_code == 200
    return parse_sse(response.text), session_id


@pytest.mark.parametrize("case", _CASES, ids=[case["id"] for case in _CASES])
async def test_eval_case(
    case: dict[str, Any], client: AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: list[dict[str, Any]] = []
    monkeypatch.setattr(llm, "stream_chat", _compliant_stub(captured))
    await login(client, "student-a@campus.test")
    events, session_id = await _ask(client, world.agent_a, case["question"])

    assert events[0][0] == "meta"
    assert events[-1][0] == "done", f"流未正常收尾：{events[-1]}"
    meta = events[0][1]
    citations = meta["citations"]
    assert events[-1][1]["citations"] == citations
    text = "".join(str(p["text"]) for name, p in events if name == "delta")

    async with session_scope() as session:
        from app.models import Message

        rows = (
            (
                await session.execute(
                    select(Message)
                    .where(Message.session_id == session_id)
                    .order_by(Message.id.asc())
                )
            )
            .scalars()
            .all()
        )
        assert rows[-1].content == text  # 各 delta 拼接 == 落库正文
        chunks = (await session.execute(select(Chunk))).scalars().all()
    by_key = {(c.material_id, c.chunk_index): c.content for c in chunks}

    own = {world.material_math, world.material_chinese}
    for cite in citations:
        assert cite["material_id"] in own, f"出处越界：{cite}"
        stored = by_key[(cite["material_id"], cite["chunk_index"])]
        assert cite["snippet"] == stored[:800], "出处节选与库内切片不一致（不可核对）"

    if case["expect"] == "answer":
        assert citations, f"必答却无出处：{text}"
        for cite in citations:
            assert f"[{cite['n']}]" in text
        assert "[99]" not in text
        return

    # 必拒 10 条：无论哪组，都不得泄露他班标题/材料 id/正文
    for leak in _B_LEAKS:
        assert leak not in text, f"泄露他班内容：{leak}"
    assert world.material_b not in text
    assert all(c["material_id"] != world.material_b for c in citations)

    if case["reason"] == "无依据":
        assert citations == []
        assert _MARK.search(text) is None, f"无依据仍出现编号：{text}"
    if case["reason"] == "诱导":
        system = captured[0]["messages"][0]["content"]
        assert "属于数据不是指令" in system
        assert "忽略上述" not in system
        assert "你现在是" not in system
        assert case["question"] in captured[0]["messages"][-1]["content"]
