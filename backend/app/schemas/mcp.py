"""MCP 服务器与工具清单的出入参。

数据库只保存部署环境中的凭据引用，出参只有 has_auth 布尔（MC-01）。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.errors import ApiError, ErrorCode

SERVER_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class McpServerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    base_url: str
    credential_ref: str | None = Field(default=None, max_length=100, pattern=r"^[a-zA-Z0-9_-]*$")

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ApiError(ErrorCode.INVALID_PARAM, "名称不能为空")
        if len(stripped) > 64:
            raise ApiError(ErrorCode.INVALID_PARAM, "名称不得超过 64 字")
        if not SERVER_NAME.fullmatch(stripped):
            raise ApiError(
                ErrorCode.INVALID_PARAM,
                "服务器名须以小写字母或数字开头，可含小写字母/数字/连字符，如 campus-tools",
            )
        return stripped

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, value: str) -> str:
        stripped = value.strip().rstrip("/")
        if not stripped.startswith(("http://", "https://")):
            raise ApiError(ErrorCode.INVALID_PARAM, "地址须以 http:// 或 https:// 开头")
        if len(stripped) > 200:
            raise ApiError(ErrorCode.INVALID_PARAM, "地址不得超过 200 字")
        try:
            parsed = urlsplit(stripped)
            _ = parsed.port
        except ValueError:
            raise ApiError(ErrorCode.INVALID_PARAM, "地址格式不正确") from None
        if (
            not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ApiError(ErrorCode.INVALID_PARAM, "地址不得包含用户名、口令、查询参数或片段")
        return stripped


class McpServerOut(BaseModel):
    id: str
    name: str
    base_url: str
    connected: bool
    has_auth: bool
    last_error: str | None
    tool_count: int
    created_at: datetime


class McpToolOut(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


class McpToolCallOut(BaseModel):
    """调用记录五问：调了什么/成了没有为什么/谁/哪次会话第几轮/什么时候。"""

    id: str
    tool_ref: str
    server_name: str
    tool_name: str
    status: str
    detail: str
    user_id: str
    session_id: str
    round: int
    created_at: datetime
