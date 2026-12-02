"""讲义自测。准入声明：需登录（get_current_user / CurrentUser），练习仅限本人和本班。"""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.routing import APIRoute

from app.core.deps import CurrentUser, DbSession
from app.core.errors import DEP_UNAVAILABLE_MESSAGE, ApiError, ErrorCode, success
from app.schemas.quiz import QuizCreate, QuizEnvelope, QuizSubmission
from app.services import quizzes


class QuizRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except OSError as exc:
                # asyncpg connection errors can surface before SQLAlchemy wraps them.
                raise ApiError(ErrorCode.STORAGE_UNREACHABLE, DEP_UNAVAILABLE_MESSAGE) from exc

        return handle


router = APIRouter(prefix="/quiz-attempts", tags=["quiz"], route_class=QuizRoute)


@router.post("", status_code=201, response_model=QuizEnvelope, summary="从本班资料生成自测")
async def create_attempt(
    data: QuizCreate, request: Request, session: DbSession, principal: CurrentUser
) -> dict[str, Any]:
    return success(request, await quizzes.create(session, principal, data), message="created")


@router.get("/{attempt_id}", response_model=QuizEnvelope, summary="查看本人自测与成绩")
async def read_attempt(
    attempt_id: str, request: Request, session: DbSession, principal: CurrentUser
) -> dict[str, Any]:
    return success(request, await quizzes.read_or_submit(session, principal, attempt_id))


@router.put("/{attempt_id}/submission", response_model=QuizEnvelope, summary="提交自测并查看出处")
async def submit_attempt(
    attempt_id: str,
    data: QuizSubmission,
    request: Request,
    session: DbSession,
    principal: CurrentUser,
) -> dict[str, Any]:
    return success(
        request, await quizzes.read_or_submit(session, principal, attempt_id, data.answers)
    )
