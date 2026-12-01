"""词法计分路由的确定性规则（AG-10 / AG-11）。"""

from __future__ import annotations

from app.models import Skill
from app.services.assistant.routing import pick_skill, score_skill


def _skill(skill_id: str, name: str, trigger: str) -> Skill:
    return Skill(
        id=skill_id,
        class_id="01HQ00000000000000000000C1",
        name=name,
        trigger_text=trigger,
        description="说明",
        source_text="来源",
    )


MATH = _skill("01HQ0000000000000000000001", "数学解题引导", "方程,去括号,分数")
CHINESE = _skill("01HQ0000000000000000000002", "语文解题引导", "春晓,默写,阅读")


def test_substring_scoring_counts_each_keyword_once() -> None:
    assert score_skill(MATH, "这道方程怎么去括号") == 2
    assert score_skill(CHINESE, "这道方程怎么去括号") == 0


def test_case_folding_both_sides() -> None:
    skill = _skill("01HQ0000000000000000000003", "英语", "Equation,GRAMMAR")
    assert score_skill(skill, "solve this equation") == 1
    assert score_skill(skill, "check grammar") == 1


def test_all_separator_kinds() -> None:
    skill = _skill("01HQ0000000000000000000004", "混合", "甲，乙、丙;丁；戊|己")
    assert score_skill(skill, "只有戊出现") == 1


def test_pick_highest_score() -> None:
    assert pick_skill([MATH, CHINESE], "这道方程怎么去括号") is MATH
    assert pick_skill([MATH, CHINESE], "春晓默写错了一句") is CHINESE


def test_tie_keeps_smaller_id() -> None:
    first = _skill("01HQ0000000000000000000001", "先", "方程")
    second = _skill("01HQ0000000000000000000002", "后", "方程")
    assert pick_skill([first, second], "解方程") is first


def test_zero_score_selects_none() -> None:
    assert pick_skill([MATH, CHINESE], "今天天气如何") is None
    assert pick_skill([], "解方程") is None


def test_keyword_must_be_contiguous_substring() -> None:
    assert score_skill(MATH, "去别的括号") == 0
