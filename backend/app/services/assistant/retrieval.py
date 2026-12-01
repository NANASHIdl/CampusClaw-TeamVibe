"""助手检索：只在智能体绑定材料内取证据（第 5 课第 6–7 步）。

与 /search 的三模式检索共用切词与打分，但范围不同：
- 范围 = 绑定材料（空绑定 → 空结果，不退化为全班检索）；
- 命中技能且学科非空时，再按「材料标题含学科词」过滤一次；
- 剔除空正文后取前 ASSISTANT_TOP_K 条，从 1 连续编号，每条截断 ASSISTANT_SNIPPET_CHARS 字。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Skill
from app.repositories import agents as agents_repo
from app.repositories import chunks as chunks_repo
from app.services.retrieval import build_grams, keyword_score


@dataclass(frozen=True, slots=True)
class Evidence:
    n: int
    material_id: str
    chunk_index: int
    title: str
    content: str

    def citation(self) -> dict[str, object]:
        return {
            "n": self.n,
            "material_id": self.material_id,
            "chunk_index": self.chunk_index,
            "title": self.title,
            "snippet": self.content,
        }


async def gather_evidence(
    session: AsyncSession,
    class_id: str,
    agent_id: str,
    question: str,
    skill: Skill | None,
) -> list[Evidence]:
    settings = get_settings()
    material_ids = await agents_repo.list_bound_material_ids(session, agent_id)
    grams = build_grams(question)
    rows = await chunks_repo.keyword_search(session, class_id, grams, material_ids=material_ids)

    scored: list[tuple[float, str, int, str, str]] = []
    for chunk, title in rows:
        if not chunk.content.strip():
            continue
        if skill is not None and skill.subject_text and skill.subject_text not in title:
            continue
        score = keyword_score(chunk.content, question, grams)
        if score <= 0:
            continue
        scored.append((score, chunk.material_id, chunk.chunk_index, title, chunk.content))

    scored.sort(key=lambda item: (-item[0], item[1], item[2]))
    return [
        Evidence(
            n=index,
            material_id=material_id,
            chunk_index=chunk_index,
            title=title,
            content=content[: settings.ASSISTANT_SNIPPET_CHARS],
        )
        for index, (_, material_id, chunk_index, title, content) in enumerate(
            scored[: settings.ASSISTANT_TOP_K], start=1
        )
    ]
