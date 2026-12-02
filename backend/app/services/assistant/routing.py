"""词法计分路由：纯代码，不调模型（AG-10 / AG-11）。

候选集由仓储给出（绑定且启用、编号升序）；本模块只做确定性计分：
关键词为提问子串得 1 分，两侧小写折叠，取最高分，同分取编号较小者，零分不选。
"""

from __future__ import annotations

from app.models import Skill
from app.services.skill_source import split_keywords


def score_skill(skill: Skill, question_folded: str) -> int:
    return sum(
        1 for keyword in split_keywords(skill.trigger_text) if keyword.lower() in question_folded
    )


def pick_skill(candidates: list[Skill], question: str) -> Skill | None:
    """candidates 必须已按编号升序；同分时严格大于才替换，即保留编号较小者。"""
    folded = question.lower()
    best: Skill | None = None
    best_score = 0
    for skill in candidates:
        score = score_skill(skill, folded)
        if score > best_score:
            best = skill
            best_score = score
    return best
