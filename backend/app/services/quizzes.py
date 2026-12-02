"""Create and grade a practice attempt within the material owner's class."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError, ErrorCode
from app.core.ids import new_ulid
from app.models import QuizAttempt
from app.repositories import chunks, quiz_attempts
from app.schemas.quiz import (
    QuizAttemptOut,
    QuizCreate,
    QuizMark,
    QuizQuestion,
    QuizResult,
    StoredQuestion,
)
from app.services.auth import Principal
from app.services.materials import get_material
from app.services.quiz_questions import generate_questions, normalize_answer


def _out(row: QuizAttempt) -> QuizAttemptOut:
    return QuizAttemptOut(
        id=row.id,
        material_id=row.material_id,
        questions=[QuizQuestion.model_validate(question) for question in row.questions],
        result=QuizResult.model_validate(row.result) if row.result is not None else None,
    )


def _grade(questions: list[StoredQuestion], answers: list[str]) -> QuizResult:
    if len(questions) != len(answers):
        raise ApiError(ErrorCode.INVALID_PARAM, "请完成所有题目")
    marks = []
    for question, answer in zip(questions, answers, strict=True):
        correct = None
        if question.kind == "choice":
            if answer not in question.options:
                raise ApiError(ErrorCode.INVALID_PARAM, "请选择有效选项")
            correct = answer == question.reference
        elif question.kind == "blank":
            correct = normalize_answer(answer) == normalize_answer(question.reference)
        marks.append(
            QuizMark(
                answer=answer, reference=question.reference, correct=correct, source=question.source
            )
        )
    return QuizResult(
        score=sum(mark.correct is True for mark in marks),
        objective_total=sum(mark.correct is not None for mark in marks),
        marks=marks,
    )


async def create(session: AsyncSession, principal: Principal, config: QuizCreate) -> QuizAttemptOut:
    material = await get_material(session, principal, config.material_id)
    if material.status != "ready":
        raise ApiError(ErrorCode.STATE_NOT_ALLOWED, "资料尚未入库，暂不能自测")
    source = await chunks.list_by_material(
        session, material.id, material.class_id, offset=0, limit=200
    )
    questions = generate_questions(source, config)
    row = QuizAttempt(
        id=new_ulid(),
        material_id=material.id,
        class_id=material.class_id,
        created_by=principal.user_id,
        questions=[question.model_dump(mode="json") for question in questions],
    )
    quiz_attempts.add(session, row)
    await session.commit()
    return _out(row)


async def read_or_submit(
    session: AsyncSession, principal: Principal, attempt_id: str, answers: list[str] | None = None
) -> QuizAttemptOut:
    if not principal.class_id:
        raise ApiError(ErrorCode.NOT_FOUND)
    row = await quiz_attempts.get_owned(
        session, attempt_id, principal.class_id, principal.user_id, lock=answers is not None
    )
    if row is None:
        raise ApiError(ErrorCode.NOT_FOUND)
    if answers is None:
        return _out(row)
    if row.result is None:
        questions = [StoredQuestion.model_validate(item) for item in row.questions]
        row.result = _grade(questions, answers).model_dump(mode="json")
        await session.commit()
    elif [mark.answer for mark in QuizResult.model_validate(row.result).marks] != answers:
        raise ApiError(ErrorCode.STATE_NOT_ALLOWED, "自测已提交，请重新出题开始下一次自测")
    return _out(row)
