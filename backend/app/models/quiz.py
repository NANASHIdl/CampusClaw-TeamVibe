"""Private practice attempts based on one course material."""

from typing import Any

from sqlalchemy import CHAR, JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class QuizAttempt(TimestampMixin, Base):
    __tablename__ = "quiz_attempts"

    id: Mapped[str] = mapped_column(CHAR(26), primary_key=True)
    class_id: Mapped[str] = mapped_column(String(26), ForeignKey("classes.id", ondelete="CASCADE"))
    material_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[str] = mapped_column(String(26), ForeignKey("users.id", ondelete="CASCADE"))
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
