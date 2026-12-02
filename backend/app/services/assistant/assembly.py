"""消息组装：五段系统消息 + 资料/工具走数据位 + 历史窗口（第 5 课第 9 步）。

系统消息只放服务端写的内容；上传资料与工具返回永远进用户消息（不可信外部输入）。
历史窗口含本轮提问：提问先落库，取末尾 6 条后把最后一条 user 换成本轮完整消息。
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape

from app.core.config import get_settings
from app.models import Message, Skill
from app.services.assistant.prompts import load_prompt
from app.services.assistant.retrieval import Evidence

logger = logging.getLogger(__name__)

ANSWER_PROMPT = "answer_v1"
CITE_PROMPT = "cite_v1"

_CITATION_MARK = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True, slots=True)
class ToolResult:
    ref: str
    text: str


def build_system(agent_prompt: str, skill: Skill | None, has_evidence: bool) -> str:
    answer = load_prompt(ANSWER_PROMPT)
    cite = load_prompt(CITE_PROMPT)

    role = agent_prompt.strip() or answer.section("default_role")
    if skill is None:
        skill_section = answer.section("no_skill")
    else:
        skill_section = f"当前技能：{skill.name}\n{skill.description}"
        if "解题引导" in skill.name:
            skill_section += "\n" + answer.section("guide_extra")
    citation_rule = cite.section("with_evidence" if has_evidence else "without_evidence")

    return answer.section("system").format(
        role=role, skill_section=skill_section, citation_rule=citation_rule
    )


def build_user_message(
    question: str,
    evidence: Sequence[Evidence],
    tool_results: Sequence[ToolResult] = (),
) -> str:
    parts = [question]
    if evidence:
        for item in evidence:
            parts.append(
                f'<资料 id="{escape(item.material_id)}">\n'
                f"[{item.n}] 材料《{escape(item.title)}》切片 {item.chunk_index}\n"
                f"{escape(item.content)}\n</资料>"
            )
    else:
        parts.append(load_prompt(ANSWER_PROMPT).section("no_evidence_note"))
    for result in tool_results:
        parts.append(f'<工具 ref="{escape(result.ref)}">\n{escape(result.text)}\n</工具>')
    return "\n\n".join(parts)


def build_messages(rows: Sequence[Message], user_message: str) -> list[dict[str, str]]:
    """rows 含本轮已落库的提问行。窗口外的历史直接丢弃，不做摘要。"""
    settings = get_settings()
    valid = [row for row in rows if row.role in ("user", "assistant") and row.content.strip()]
    window = valid[-settings.ASSISTANT_CONTEXT_MESSAGES :]
    messages = [
        {"role": row.role, "content": row.content[: settings.ASSISTANT_CONTEXT_CHARS]}
        for row in window
    ]
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"] = user_message
    else:
        messages.append({"role": "user", "content": user_message})
    logger.info("context_built", extra={"history_count": len(messages)})
    return messages


def strip_citation_marks(text: str, allowed: set[int]) -> str:
    """只保留指向真实命中的 [n]；落空时 allowed 为空集，全部剥掉（CV-09 / CV-10）。"""
    return _CITATION_MARK.sub(
        lambda matched: matched.group(0) if int(matched.group(1)) in allowed else "", text
    )


class CitationFilter:
    """增量剥编号：跨 delta 的半个 `[12` 先扣住，凑齐再判。

    保证各 delta 拼接 == 落库正文（CV-08），同时非法编号不出现在任何一帧（CV-09）。
    """

    def __init__(self, allowed: set[int]) -> None:
        self._allowed = allowed
        self._pending = ""

    def feed(self, text: str) -> str:
        self._pending += text
        index = self._pending.rfind("[")
        if index != -1 and re.fullmatch(r"\[\d*", self._pending[index:]):
            safe, self._pending = self._pending[:index], self._pending[index:]
        else:
            safe, self._pending = self._pending, ""
        return strip_citation_marks(safe, self._allowed)

    def flush(self) -> str:
        tail, self._pending = self._pending, ""
        return strip_citation_marks(tail, self._allowed)
