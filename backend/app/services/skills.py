"""技能业务：source 提交 → 解析 → 引用校验 → 落库。

写仅教师；班内名称唯一（预检查给可读提示，唯一约束兜底）；
删除同时清掉绑定（外键 CASCADE，SK-06）。
工具引用四项校验：格式（解析器）→ 本班已登记 → 已连接 → 在最近发现清单内。
"""

from __future__ import annotations

import json

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError, ErrorCode
from app.core.ids import new_ulid
from app.models import Skill
from app.repositories import mcp as mcp_repo
from app.repositories import skills as skills_repo
from app.services.auth import Principal
from app.services.skill_source import ParsedSkill, parse_skill_source


def _require_class(principal: Principal) -> str:
    if not principal.class_id:
        raise ApiError(ErrorCode.NOT_FOUND)
    return principal.class_id


async def _validate_tool_refs(session: AsyncSession, class_id: str, tools: list[str]) -> None:
    for ref in tools:
        if "@" not in ref:
            continue  # 内置 knowledge_search，格式已在解析器校验
        tool_name, server_name = ref.split("@", 1)
        server = await mcp_repo.get_server_by_name(session, class_id, server_name)
        if server is None:
            # 查不到登记按不存在处理，与访问不存在编号完全一致
            raise ApiError(ErrorCode.NOT_FOUND)
        if not server.connected:
            raise ApiError(
                ErrorCode.INVALID_PARAM, f"服务器「{server_name}」未连接，请先连接后再保存技能"
            )
        if not await mcp_repo.tool_in_catalog(session, server.id, tool_name):
            raise ApiError(
                ErrorCode.INVALID_PARAM,
                f"工具「{tool_name}」不在服务器「{server_name}」最近一次发现的清单内",
            )


def _apply_parsed(skill: Skill, parsed: ParsedSkill, source: str) -> None:
    skill.name = parsed.name
    skill.trigger_text = parsed.trigger_text
    skill.subject_text = parsed.subject_text
    skill.description = parsed.description
    skill.tools_json = json.dumps(parsed.tools, ensure_ascii=False)
    skill.source_text = source
    skill.enabled = parsed.enabled


async def list_skills(session: AsyncSession, principal: Principal) -> list[Skill]:
    return await skills_repo.list_in_class(session, _require_class(principal))


async def get_skill(session: AsyncSession, principal: Principal, skill_id: str) -> Skill:
    skill = await skills_repo.get_in_class(session, skill_id, _require_class(principal))
    if skill is None:
        raise ApiError(ErrorCode.NOT_FOUND)
    return skill


async def create_skill(session: AsyncSession, principal: Principal, source: str) -> Skill:
    class_id = _require_class(principal)
    parsed = parse_skill_source(source)
    await _validate_tool_refs(session, class_id, parsed.tools)
    if await skills_repo.name_taken(session, class_id, parsed.name):
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名技能")

    skill = Skill(id=new_ulid(), class_id=class_id, seed_key=None)
    _apply_parsed(skill, parsed, source)
    skills_repo.add(session, skill)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名技能") from None
    return skill


async def update_skill(
    session: AsyncSession, principal: Principal, skill_id: str, source: str
) -> Skill:
    class_id = _require_class(principal)
    skill = await skills_repo.get_in_class(session, skill_id, class_id)
    if skill is None:
        raise ApiError(ErrorCode.NOT_FOUND)
    parsed = parse_skill_source(source)
    await _validate_tool_refs(session, class_id, parsed.tools)
    if await skills_repo.name_taken(session, class_id, parsed.name, exclude_id=skill_id):
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名技能")

    _apply_parsed(skill, parsed, source)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(ErrorCode.INVALID_PARAM, "班内已存在同名技能") from None
    return skill


async def delete_skill(session: AsyncSession, principal: Principal, skill_id: str) -> str:
    class_id = _require_class(principal)
    deleted = await skills_repo.delete_in_class(session, skill_id, class_id)
    if not deleted:
        raise ApiError(ErrorCode.NOT_FOUND)
    await session.commit()
    return skill_id
