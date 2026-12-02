"""智能体与两份绑定。归属条件（id + class_id）写进查询（AGENTS.md §1.1）。"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Skill, TutorAgent, TutorAgentMaterial, TutorAgentSkill
from app.repositories.base import affected_rows


def add(session: AsyncSession, agent: TutorAgent) -> None:
    session.add(agent)


async def get_in_class(
    session: AsyncSession,
    agent_id: str,
    class_id: str,
    *,
    enabled_only: bool = False,
    for_update: bool = False,
) -> TutorAgent | None:
    statement = select(TutorAgent).where(TutorAgent.id == agent_id, TutorAgent.class_id == class_id)
    if enabled_only:
        statement = statement.where(TutorAgent.enabled.is_(True))
    if for_update:
        statement = statement.with_for_update()
    result = await session.execute(statement)
    return result.scalar_one_or_none()


async def list_in_class(
    session: AsyncSession, class_id: str, *, enabled_only: bool = False
) -> list[TutorAgent]:
    statement = select(TutorAgent).where(TutorAgent.class_id == class_id)
    if enabled_only:
        statement = statement.where(TutorAgent.enabled.is_(True))
    result = await session.execute(statement.order_by(TutorAgent.id.asc()))
    return list(result.scalars().all())


async def name_taken(
    session: AsyncSession, class_id: str, name: str, exclude_id: str | None = None
) -> bool:
    statement = select(TutorAgent.id).where(
        TutorAgent.class_id == class_id, TutorAgent.name == name
    )
    if exclude_id is not None:
        statement = statement.where(TutorAgent.id != exclude_id)
    result = await session.execute(statement.limit(1))
    return result.first() is not None


async def delete_in_class(session: AsyncSession, agent_id: str, class_id: str) -> int:
    result = await session.execute(
        delete(TutorAgent).where(TutorAgent.id == agent_id, TutorAgent.class_id == class_id)
    )
    return affected_rows(result)


async def get_bindings(session: AsyncSession, agent_id: str) -> tuple[list[str], list[str]]:
    skills = await session.execute(
        select(TutorAgentSkill.skill_id)
        .where(TutorAgentSkill.agent_id == agent_id)
        .order_by(TutorAgentSkill.skill_id.asc())
    )
    materials = await session.execute(
        select(TutorAgentMaterial.material_id)
        .where(TutorAgentMaterial.agent_id == agent_id)
        .order_by(TutorAgentMaterial.material_id.asc())
    )
    return [str(row[0]) for row in skills.all()], [str(row[0]) for row in materials.all()]


async def replace_bindings(
    session: AsyncSession, agent_id: str, skill_ids: list[str], material_ids: list[str]
) -> None:
    """绑定是关系不是快照：整体替换，下一次提问即按新关系作答。"""
    await session.execute(delete(TutorAgentSkill).where(TutorAgentSkill.agent_id == agent_id))
    await session.execute(delete(TutorAgentMaterial).where(TutorAgentMaterial.agent_id == agent_id))
    session.add_all([TutorAgentSkill(agent_id=agent_id, skill_id=sid) for sid in skill_ids])
    session.add_all(
        [TutorAgentMaterial(agent_id=agent_id, material_id=mid) for mid in material_ids]
    )


async def list_bound_skills(session: AsyncSession, agent_id: str, class_id: str) -> list[Skill]:
    """路由候选集：该智能体绑定且启用的技能，按编号升序（AG-10/AG-11）。"""
    result = await session.execute(
        select(Skill)
        .join(TutorAgentSkill, TutorAgentSkill.skill_id == Skill.id)
        .where(
            TutorAgentSkill.agent_id == agent_id,
            Skill.class_id == class_id,
            Skill.enabled.is_(True),
        )
        .order_by(Skill.id.asc())
    )
    return list(result.scalars().all())


async def list_bound_material_ids(session: AsyncSession, agent_id: str) -> list[str]:
    result = await session.execute(
        select(TutorAgentMaterial.material_id).where(TutorAgentMaterial.agent_id == agent_id)
    )
    return [str(row[0]) for row in result.all()]
