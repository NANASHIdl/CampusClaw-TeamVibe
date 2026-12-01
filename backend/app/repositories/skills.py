"""技能读写。归属条件（id + class_id）写进查询（AGENTS.md §1.1）。"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Skill
from app.repositories.base import affected_rows


def add(session: AsyncSession, skill: Skill) -> None:
    session.add(skill)


async def get_in_class(session: AsyncSession, skill_id: str, class_id: str) -> Skill | None:
    result = await session.execute(
        select(Skill).where(Skill.id == skill_id, Skill.class_id == class_id)
    )
    return result.scalar_one_or_none()


async def list_in_class(session: AsyncSession, class_id: str) -> list[Skill]:
    result = await session.execute(
        select(Skill).where(Skill.class_id == class_id).order_by(Skill.id.asc())
    )
    return list(result.scalars().all())


async def list_by_ids_in_class(
    session: AsyncSession, skill_ids: list[str], class_id: str
) -> list[Skill]:
    if not skill_ids:
        return []
    result = await session.execute(
        select(Skill).where(Skill.id.in_(skill_ids), Skill.class_id == class_id)
    )
    return list(result.scalars().all())


async def name_taken(
    session: AsyncSession, class_id: str, name: str, exclude_id: str | None = None
) -> bool:
    statement = select(Skill.id).where(Skill.class_id == class_id, Skill.name == name)
    if exclude_id is not None:
        statement = statement.where(Skill.id != exclude_id)
    result = await session.execute(statement.limit(1))
    return result.first() is not None


async def get_by_seed_key(session: AsyncSession, seed_key: str) -> Skill | None:
    result = await session.execute(select(Skill).where(Skill.seed_key == seed_key))
    return result.scalar_one_or_none()


async def delete_in_class(session: AsyncSession, skill_id: str, class_id: str) -> int:
    """删除技能；绑定行由外键 CASCADE 一并清掉（SK-06）。"""
    result = await session.execute(
        delete(Skill).where(Skill.id == skill_id, Skill.class_id == class_id)
    )
    return affected_rows(result)
