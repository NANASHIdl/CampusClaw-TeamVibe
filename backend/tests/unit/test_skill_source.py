"""技能文件解析器单测（SK-01…SK-05 的进程内可验部分）。"""

from __future__ import annotations

import pytest
from app.core.errors import ApiError
from app.services.skill_source import parse_skill_source

GOOD = (
    "名称：数学引导\n适用条件：方程,去括号\n启用：是\n工具：knowledge_search\n\n"
    "先指出下一步该检查什么。"
)


def test_parse_good() -> None:
    parsed = parse_skill_source(GOOD)
    assert parsed.name == "数学引导"
    assert parsed.trigger_text == "方程,去括号"
    assert parsed.tools == ["knowledge_search"]
    assert parsed.enabled is True
    assert parsed.description == "先指出下一步该检查什么。"


def test_tool_ref_accepted() -> None:
    parsed = parse_skill_source(GOOD.replace("knowledge_search", "formula_hint@campus-tools"))
    assert parsed.tools == ["formula_hint@campus-tools"]


@pytest.mark.parametrize(
    "bad",
    [
        GOOD.replace("\n\n", "\n"),
        GOOD.replace("先指出下一步该检查什么。", ""),
        GOOD.replace("名称：数学引导\n", "名称：数学引导\n名称：又一个\n"),
        GOOD.replace("启用：是", "颜色：红"),
        GOOD.replace("适用条件：方程,去括号\n", ""),
        GOOD.replace("启用：是", "启用：maybe"),
        GOOD.replace("knowledge_search", "Bad-Tool@x"),
        GOOD.replace("knowledge_search", ""),
        "名称：长" * 3000 + "\n适用条件：x\n启用：是\n\n正文",
    ],
)
def test_parse_rejects(bad: str) -> None:
    with pytest.raises(ApiError) as exc:
        parse_skill_source(bad)
    assert exc.value.code == 1001


def test_sk01_crlf_matches_lf() -> None:
    lf = GOOD + "\n再给一个例子。"
    crlf = lf.replace("\n", "\r\n")
    assert parse_skill_source(crlf) == parse_skill_source(lf)
