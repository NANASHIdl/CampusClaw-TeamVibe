"""技能文件解析：空行以上中文键元数据，空行以下说明正文。

课件第 5 课《技能文件格式》：五项中文键（名称/适用条件/资料/工具/启用），
忽略 `#` 注释行；名称/适用条件/启用必填；重复字段、未定义字段、缺正文一律拒绝。
所有拒绝都给面向教师的可读中文提示（SK-02 / SK-03 / SK-04）。

本模块是纯函数，不碰数据库；工具引用的存在/可用/清单三项校验在 services/skills.py。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.errors import ApiError, ErrorCode

# 适用条件与工具列表共用的切词分隔符：中英文逗号、顿号、分号、竖线
SEPARATORS = re.compile(r"[,，、;；|]")

# 工具引用「工具名@服务器名」：工具名小写开头不含连字符，服务器名允许连字符
TOOL_REF = re.compile(r"^[a-z][a-z0-9_]*@[a-z0-9][a-z0-9-]*$")

BUILTIN_TOOL = "knowledge_search"

_FIELDS = ("名称", "适用条件", "资料", "工具", "启用")
_REQUIRED = ("名称", "适用条件", "启用")

SOURCE_MAX = 8000
NAME_MAX = 32
TRIGGER_MAX = 120
DESCRIPTION_MAX = 2000
SUBJECT_MAX = 32


@dataclass(frozen=True, slots=True)
class ParsedSkill:
    name: str
    trigger_text: str
    subject_text: str
    tools: list[str]
    description: str
    enabled: bool


def _bad(message: str) -> ApiError:
    return ApiError(ErrorCode.INVALID_PARAM, message)


def split_keywords(text: str) -> list[str]:
    return [part.strip() for part in SEPARATORS.split(text) if part.strip()]


def parse_skill_source(source: str) -> ParsedSkill:
    if len(source) > SOURCE_MAX:
        raise _bad(f"技能文件不得超过 {SOURCE_MAX} 字")
    if not source.strip():
        raise _bad("技能文件不能为空")

    parts = re.split(r"\r?\n[ \t]*\r?\n", source, maxsplit=1)
    if len(parts) < 2:
        raise _bad("缺少空行：空行以上写元数据，空行以下写说明正文")
    meta, body = parts
    description = body.strip()
    if not description:
        raise _bad("空行以下缺少说明正文")
    if len(description) > DESCRIPTION_MAX:
        raise _bad(f"说明不得超过 {DESCRIPTION_MAX} 字")

    fields: dict[str, str] = {}
    for raw in meta.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("：")
        if not sep:
            key, sep, value = line.partition(":")
        if not sep:
            raise _bad(f"元数据行「{line}」缺少冒号，应写成「字段：值」")
        key = key.strip()
        if key not in _FIELDS:
            raise _bad(f"未定义的字段「{key}」，只接受 {'/'.join(_FIELDS)}")
        if key in fields:
            raise _bad(f"字段「{key}」重复出现，每个字段只能写一行")
        fields[key] = value.strip()

    for key in _REQUIRED:
        if key not in fields:
            raise _bad(f"缺少必填字段「{key}」")

    name = fields["名称"]
    if not name:
        raise _bad("名称不能为空")
    if len(name) > NAME_MAX:
        raise _bad(f"名称不得超过 {NAME_MAX} 字")

    trigger = fields["适用条件"]
    if not trigger:
        raise _bad("适用条件不能为空")
    if len(trigger) > TRIGGER_MAX:
        raise _bad(f"适用条件不得超过 {TRIGGER_MAX} 字")

    subject = fields.get("资料", "")
    if len(subject) > SUBJECT_MAX:
        raise _bad(f"资料范围不得超过 {SUBJECT_MAX} 字")

    enabled_text = fields["启用"]
    if enabled_text not in ("是", "否"):
        raise _bad("启用只能是「是」或「否」")

    tools: list[str] = []
    if "工具" in fields:
        tools = split_keywords(fields["工具"])
        if not tools:
            raise _bad(f"工具不能为空：只接受 {BUILTIN_TOOL} 或 工具名@服务器名")
    for tool in tools:
        if tool != BUILTIN_TOOL and not TOOL_REF.match(tool):
            raise _bad(
                f"工具「{tool}」不合法：只接受 {BUILTIN_TOOL} 或 工具名@服务器名"
                "（工具名小写开头、不含连字符）"
            )

    return ParsedSkill(
        name=name,
        trigger_text=trigger,
        subject_text=subject,
        tools=tools,
        description=description.replace("\r\n", "\n"),
        enabled=enabled_text == "是",
    )
