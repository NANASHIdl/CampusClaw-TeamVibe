"""智能体、技能、会话、消息与提问日志。

字典条目：docs/data-dictionary.md § tutor_agents / skills / sessions / messages / ask_logs
规约依据：openspec/changes/2026-12-01-assistant-mcp/specs/{agent-skills,assistant-stream}/spec.md

归属条件（class_id / user_id）一律写进 repositories 的查询，不在业务层事后判断。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class TutorAgent(TimestampMixin, Base):
    __tablename__ = "tutor_agents"
    __table_args__ = (
        UniqueConstraint("class_id", "name", name="uq_tutor_agents_class_name"),
        Index("ix_tutor_agents_class", "class_id"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    class_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    # 角色提示词 ≤2000 字（schemas 校验）；空串 = 回退默认角色设定
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Skill(TimestampMixin, Base):
    __tablename__ = "skills"
    __table_args__ = (
        UniqueConstraint("class_id", "name", name="uq_skills_class_name"),
        Index("ix_skills_class", "class_id"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    class_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_text: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # JSON 数组字符串：["knowledge_search"] 或 ["formula_hint@campus-tools"]
    tools_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    subject_text: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # 预置技能幂等键；教师自建为 NULL
    seed_key: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)


class TutorAgentSkill(Base):
    __tablename__ = "tutor_agent_skills"

    agent_id: Mapped[str] = mapped_column(
        String(26),
        ForeignKey("tutor_agents.id", ondelete="CASCADE"),
        primary_key=True,
    )
    skill_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True
    )


class TutorAgentMaterial(Base):
    __tablename__ = "tutor_agent_materials"

    agent_id: Mapped[str] = mapped_column(
        String(26),
        ForeignKey("tutor_agents.id", ondelete="CASCADE"),
        primary_key=True,
    )
    material_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("materials.id", ondelete="CASCADE"), primary_key=True
    )


class Session(TimestampMixin, Base):
    __tablename__ = "sessions"
    __table_args__ = (
        Index("ix_sessions_user_updated", "user_id", "updated_at"),
        Index("ix_sessions_class", "class_id"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    class_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # 建会话时选定，此后不变；智能体停用不影响已有会话
    agent_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("tutor_agents.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(30), nullable=False, default="新会话")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Message(TimestampMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        Index("ix_messages_session", "session_id", "id"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # 仅助手消息：引用列表 JSON 与命中技能名
    citations_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    skill_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    prompt_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class AskLog(TimestampMixin, Base):
    """提问观测：只记长度与结果，不记提问原文（06 §8）。"""

    __tablename__ = "ask_logs"
    __table_args__ = (
        CheckConstraint("outcome IN ('ok', 'no_hit', 'failed')", name="ck_ask_logs_outcome"),
        Index("ix_ask_logs_class", "class_id"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    class_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    outcome: Mapped[str] = mapped_column(String(10), nullable=False)
    hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    question_len: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
