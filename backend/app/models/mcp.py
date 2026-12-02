"""MCP 服务器登记、工具清单缓存与调用记录。

字典条目：docs/data-dictionary.md § mcp_servers / mcp_tools / mcp_tool_calls
规约依据：openspec/changes/2026-12-01-assistant-mcp/specs/mcp-tools/spec.md

`mcp_servers.credential_ref` 仅引用部署环境中的机密值，数据库与响应均不含令牌原值；
宿主调用时放进 Authorization 头。`mcp_tool_calls` 只增不改，服务器删除后记录保留。
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class McpServer(TimestampMixin, Base):
    __tablename__ = "mcp_servers"
    __table_args__ = (
        UniqueConstraint("class_id", "name", name="uq_mcp_servers_class_name"),
        Index("ix_mcp_servers_class", "class_id"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    class_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    base_url: Mapped[str] = mapped_column(String(200), nullable=False)
    # 指向部署环境凭据映射的非机密标识
    credential_ref: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_error: Mapped[str | None] = mapped_column(String(200), nullable=True)


class McpTool(TimestampMixin, Base):
    __tablename__ = "mcp_tools"
    __table_args__ = (
        UniqueConstraint("server_id", "name", name="uq_mcp_tools_server_name"),
        Index("ix_mcp_tools_server", "server_id"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    server_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    input_schema_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class McpToolCall(TimestampMixin, Base):
    """调用记录：回答五问（调了什么/成了没有/谁/哪次会话第几轮/什么时候）。只增不改。"""

    __tablename__ = "mcp_tool_calls"
    __table_args__ = (
        CheckConstraint("status IN ('ok', 'rejected', 'error')", name="ck_mcp_tool_calls_status"),
        Index("ix_mcp_tool_calls_class_created", "class_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    class_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    # 名称快照：服务器删除后记录仍可展示归属
    server_name: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_ref: Mapped[str] = mapped_column(String(140), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    # 成功=返回节选；失败/被拒=原因
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    user_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    round: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
