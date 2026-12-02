"""智能体路由。

准入声明：写操作用 require_role("teacher")（TeacherOnly → 404 1202）；
读操作需登录（get_current_user / CurrentUser），学生只见已启用。
班级由会话决定，请求里的任何 class_id 不采信。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from app.core.deps import CurrentUser, DbSession, TeacherOnly
from app.core.errors import success
from app.schemas.assistant import AgentIn, AgentOut
from app.services import agents as agents_service
from app.services.agents import AgentWithBindings

router = APIRouter(prefix="/agents", tags=["agents"])


def _to_out(item: AgentWithBindings) -> AgentOut:
    agent = item.agent
    return AgentOut(
        id=agent.id,
        name=agent.name,
        prompt=agent.prompt,
        enabled=agent.enabled,
        skill_ids=item.skill_ids,
        material_ids=item.material_ids,
        created_at=agent.created_at,
    )


@router.get("", summary="智能体列表（教师见全部，学生只见已启用）")
async def list_agents(
    request: Request, session: DbSession, principal: CurrentUser
) -> dict[str, Any]:
    items = await agents_service.list_agents(session, principal)
    return success(request, [_to_out(item) for item in items])


@router.post("", summary="创建智能体并绑定技能/材料（教师）", status_code=201)
async def create_agent(
    request: Request, session: DbSession, principal: TeacherOnly, data: AgentIn
) -> dict[str, Any]:
    item = await agents_service.create_agent(session, principal, data)
    return success(request, _to_out(item), message="created")


@router.get("/{agent_id}", summary="智能体详情（学生读未启用按不存在）")
async def read_agent(
    agent_id: str, request: Request, session: DbSession, principal: CurrentUser
) -> dict[str, Any]:
    item = await agents_service.get_agent(session, principal, agent_id)
    return success(request, _to_out(item))


@router.put("/{agent_id}", summary="整体替换智能体与绑定（教师）")
async def update_agent(
    agent_id: str,
    request: Request,
    session: DbSession,
    principal: TeacherOnly,
    data: AgentIn,
) -> dict[str, Any]:
    item = await agents_service.update_agent(session, principal, agent_id, data)
    return success(request, _to_out(item))
