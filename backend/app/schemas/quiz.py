"""Lecture quiz requests and public responses."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

QuestionKind = Literal["choice", "blank", "short"]
Count = Annotated[int, Field(strict=True, ge=0, le=4)]
Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class QuizCreate(BaseModel):
    material_id: str = Field(min_length=1, max_length=26)
    choice: Count = 2
    blank: Count = 2
    short: Count = 2

    @model_validator(mode="after")
    def require_questions(self) -> Self:
        if not (self.choice + self.blank + self.short):
            raise ValueError("至少选择一道题")
        return self


class QuizSubmission(BaseModel):
    answers: list[Answer] = Field(min_length=1, max_length=12)


class QuizQuestion(BaseModel):
    kind: QuestionKind
    prompt: str
    options: list[str] = Field(default_factory=list)


class QuizSource(BaseModel):
    chunk_index: int
    excerpt: str


class StoredQuestion(QuizQuestion):
    reference: str
    source: QuizSource


class QuizMark(BaseModel):
    answer: str
    reference: str
    correct: bool | None
    source: QuizSource


class QuizResult(BaseModel):
    score: int
    objective_total: int
    marks: list[QuizMark]


class QuizAttemptOut(BaseModel):
    id: str
    material_id: str
    questions: list[QuizQuestion]
    result: QuizResult | None


class QuizEnvelope(BaseModel):
    code: int
    message: str
    data: QuizAttemptOut
    request_id: str
