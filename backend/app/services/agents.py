"""智能体业务：列表/详情/创建/整体替换（含两份绑定）。

写仅教师（准入在 core/deps.require_role）；学生只读已启用。
绑定只能指向本班资源，跨班与不存在一律 1301（AG-04）。
事务边界在本文件；repositories/ 不 commit（02 §5）。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError, ErrorCode
from app.core.ids import new_ulid
from app.models import TutorAgent
from app.repositories import agents as agents_repo
from app.repositories import materials as materials_repo
from app.repositories import skills as skills_repo
from app.schemas.assistant import AgentIn
from app.services.auth import Principal


@dataclass(frozen=True, slots=True)
class AgentWithBindings:
    agent: TutorAgent
    skill_ids: list[str]
    material_ids: list[str]


def _require_class(principal: Principal) -> str:
    if not principal.class_id:
        raise ApiError(ErrorCode.NOT_FOUND)
    return principal.class_id


def _dedupe(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(ids))


async def _validate_bindings(
    session: AsyncSession, class_id: str, skill_ids: list[str], material_ids: list[str]
) -> None:
    """任一编号不在本班即整体按不存在处理，不落半批数据（AG-04）。"""
    if skill_ids:
        found = await skills_repo.list_by_ids_in_class(session, skill_ids, class_id)
        if len(found) != len(skill_ids):
            raise ApiError(ErrorCode.NOT_FOUND)
    if material_ids:
        found_m = await materials_repo.list_by_ids_in_class(session, material_ids, class_id)
        if len(found_m) != len(material_ids):
            raise ApiError(ErrorCode.NOT_FOUND)


async def list_agents(session: AsyncSession, principal: Principal) -> list[AgentWithBindings]:
    class_id = _require_class(principal)
    rows = await agents_repo.list_in_class(
        session, class_id, enabled_only=principal.role != "teacher"
    )
    result: list[AgentWithBindings] = []
    for agent in rows:
        skill_ids, material_ids = await agents_repo.get_bindings(session, agent.id)
        result.append(AgentWithBindings(agent, skill_ids, material_ids))
    return result


async def get_agent(
    session: AsyncSession, principal: Principal, agent_id: str
) -> AgentWithBindings:
    class_id = _require_class(principal)
    agent = await agents_repo.get_in_class(
        session, agent_id, class_id, enabled_only=principal.role != "teacher"
    )
    if agent is None:
        raise ApiError(ErrorCode.NOT_FOUND)
    skill_ids, material_ids = await agents_repo.get_bindings(session, agent.id)
    return AgentWithBindings(agent, skill_ids, material_ids)


async def create_agent(
    session: AsyncSession, principal: Principal, data: AgentIn
) -> AgentWithBindings:
    class_id = _require_class(principal)
    skill_ids = _dedupe(data.skill_ids)
    material_ids = _dedupe(data.material_ids)
    await _validate_bindings(session, class_id, skill_ids, material_ids)
    if await agents_repo.name_taken(session, class_id, data.name):
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名智能体")

    agent = TutorAgent(
        id=new_ulid(),
        class_id=class_id,
        name=data.name,
        prompt=data.prompt,
        enabled=data.enabled,
    )
    agents_repo.add(session, agent)
    await agents_repo.replace_bindings(session, agent.id, skill_ids, material_ids)
    try:
        await session.commit()
    except IntegrityError:
        # 唯一约束兜底：并发同名时预检查可能漏过（02 §5）
        await session.rollback()
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名智能体") from None
    return AgentWithBindings(agent, skill_ids, material_ids)


async def update_agent(
    session: AsyncSession, principal: Principal, agent_id: str, data: AgentIn
) -> AgentWithBindings:
    class_id = _require_class(principal)
    agent = await agents_repo.get_in_class(session, agent_id, class_id, for_update=True)
    if agent is None:
        raise ApiError(ErrorCode.NOT_FOUND)
    skill_ids = _dedupe(data.skill_ids)
    material_ids = _dedupe(data.material_ids)
    await _validate_bindings(session, class_id, skill_ids, material_ids)
    if await agents_repo.name_taken(session, class_id, data.name, exclude_id=agent_id):
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名智能体")

    agent.name = data.name
    agent.prompt = data.prompt
    agent.enabled = data.enabled
    await agents_repo.replace_bindings(session, agent.id, skill_ids, material_ids)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名智能体") from None
    return AgentWithBindings(agent, skill_ids, material_ids)
