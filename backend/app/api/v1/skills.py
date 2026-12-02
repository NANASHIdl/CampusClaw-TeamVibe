"""技能路由。

准入声明：写操作用 require_role("teacher")（TeacherOnly → 404 1202）；
读操作需登录（get_current_user / CurrentUser）。技能以整份 source 文件提交，
解析与校验在 services/，这里只做绑定与信封。
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request

from app.core.deps import CurrentUser, DbSession, TeacherOnly
from app.core.errors import success
from app.models import Skill
from app.schemas.assistant import SkillDeleteOut, SkillIn, SkillOut
from app.services import skills as skills_service

router = APIRouter(prefix="/skills", tags=["skills"])


def _to_out(skill: Skill) -> SkillOut:
    return SkillOut(
        id=skill.id,
        name=skill.name,
        trigger=skill.trigger_text,
        subject=skill.subject_text,
        tools=json.loads(skill.tools_json),
        description=skill.description,
        source=skill.source_text,
        enabled=skill.enabled,
        seed_key=skill.seed_key,
        created_at=skill.created_at,
    )


@router.get("", summary="技能列表（本班）")
async def list_skills(
    request: Request, session: DbSession, principal: CurrentUser
) -> dict[str, Any]:
    items = await skills_service.list_skills(session, principal)
    return success(request, [_to_out(skill) for skill in items])


@router.post("", summary="以 source 文件新建技能（教师）", status_code=201)
async def create_skill(
    request: Request, session: DbSession, principal: TeacherOnly, data: SkillIn
) -> dict[str, Any]:
    skill = await skills_service.create_skill(session, principal, data.source)
    return success(request, _to_out(skill), message="created")


@router.get("/{skill_id}", summary="技能详情（含 source 原文，可取回再编辑）")
async def read_skill(
    skill_id: str, request: Request, session: DbSession, principal: CurrentUser
) -> dict[str, Any]:
    skill = await skills_service.get_skill(session, principal, skill_id)
    return success(request, _to_out(skill))


@router.put("/{skill_id}", summary="以 source 文件整体替换技能（教师）")
async def update_skill(
    skill_id: str,
    request: Request,
    session: DbSession,
    principal: TeacherOnly,
    data: SkillIn,
) -> dict[str, Any]:
    skill = await skills_service.update_skill(session, principal, skill_id, data.source)
    return success(request, _to_out(skill))


@router.delete("/{skill_id}", summary="删除技能并清掉绑定（教师）")
async def delete_skill(
    skill_id: str, request: Request, session: DbSession, principal: TeacherOnly
) -> dict[str, Any]:
    deleted_id = await skills_service.delete_skill(session, principal, skill_id)
    return success(request, SkillDeleteOut(id=deleted_id))
