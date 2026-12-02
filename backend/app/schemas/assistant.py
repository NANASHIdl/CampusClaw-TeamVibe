"""智能体与技能的出入参。

结构校验在这里（02 §4）。长度/为空的可读提示用 ApiError 直接抛出：
全局 RequestValidationError 处理器只回通用文案，而 AG-03 / SK-02 要求
message 指明具体字段与问题。
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.errors import ApiError, ErrorCode


class AgentIn(BaseModel):
    name: str
    prompt: str = ""
    enabled: bool = True
    skill_ids: list[str] = Field(default_factory=list)
    material_ids: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ApiError(ErrorCode.INVALID_PARAM, "名称不能为空")
        if len(stripped) > 64:
            raise ApiError(ErrorCode.INVALID_PARAM, "名称不得超过 64 字")
        return stripped

    @field_validator("prompt")
    @classmethod
    def _prompt(cls, value: str) -> str:
        if len(value) > 2000:
            raise ApiError(ErrorCode.INVALID_PARAM, "提示词不得超过 2000 字")
        return value


class AgentOut(BaseModel):
    id: str
    name: str
    prompt: str
    enabled: bool
    skill_ids: list[str]
    material_ids: list[str]
    created_at: datetime


class SkillIn(BaseModel):
    source: str

    @field_validator("source")
    @classmethod
    def _source(cls, value: str) -> str:
        if not value.strip():
            raise ApiError(ErrorCode.INVALID_PARAM, "技能文件不能为空")
        return value


class SkillOut(BaseModel):
    id: str
    name: str
    trigger: str
    subject: str
    tools: list[str]
    description: str
    source: str
    enabled: bool
    seed_key: str | None
    created_at: datetime


class SkillDeleteOut(BaseModel):
    id: str


class SessionIn(BaseModel):
    agent_id: str | None = None


class SessionOut(BaseModel):
    id: str
    agent_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    citations: list[dict[str, object]]
    skill_name: str | None
    prompt_version: int | None
    truncated: bool
    created_at: datetime


class SessionDetailOut(SessionOut):
    messages: list[MessageOut]


class AskIn(BaseModel):
    content: str

    @field_validator("content")
    @classmethod
    def _content(cls, value: str) -> str:
        compact = "".join(value.split())
        if not 2 <= len(compact) <= 500:
            raise ApiError(ErrorCode.INVALID_PARAM, "提问长度须为 2–500 字")
        return value.strip()
