"""An attempt is readable and writable only by its owner, while its material is available."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Material, QuizAttempt


def add(session: AsyncSession, attempt: QuizAttempt) -> None:
    session.add(attempt)


async def get_owned(
    session: AsyncSession, attempt_id: str, class_id: str, user_id: str, *, lock: bool
) -> QuizAttempt | None:
    query = (
        select(QuizAttempt)
        .join(Material, Material.id == QuizAttempt.material_id)
        .where(
            QuizAttempt.id == attempt_id,
            QuizAttempt.class_id == class_id,
            QuizAttempt.created_by == user_id,
            Material.class_id == class_id,
            Material.deleted_at.is_(None),
        )
    )
    if lock:
        query = query.with_for_update(of=QuizAttempt)
    return await session.scalar(query)
