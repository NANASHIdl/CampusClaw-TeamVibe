"""Extract self-test questions and their exact sources from ordered material chunks."""

import re
import unicodedata
from dataclasses import dataclass
from random import SystemRandom

from app.core.errors import ApiError, ErrorCode
from app.models import Chunk
from app.schemas.quiz import QuestionKind, QuizCreate, QuizSource, StoredQuestion

_SENTENCES = re.compile(r"(?<=[。！？!?])|(?<=\.)\s+|\n+")
_DEFINITION = re.compile(
    r"^([^，,；;：:]{2,36}?)(?:是指|指的是|定义为|称为|是|指|[:：]\s*|\s+(?:is|are|means)\s+)"
    r"([^，,；;。！？!?\.]{2,24})(?=[，,；;。！？!?\.]|$)",
    re.IGNORECASE,
)
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9-]{3,19}|[\u3400-\u9fff]{2,6}|\d+(?:\.\d+)?")
_RANDOM = SystemRandom()


def normalize_answer(value: str) -> str:
    return "".join(unicodedata.normalize("NFKC", value).casefold().split())


@dataclass(frozen=True)
class Fact:
    source: QuizSource
    cue: str
    start: int
    end: int

    @property
    def answer(self) -> str:
        return self.source.excerpt[self.start : self.end]

    @property
    def cloze(self) -> str:
        return f"{self.source.excerpt[: self.start]}____{self.source.excerpt[self.end :]}"


def _facts(chunks: list[Chunk]) -> list[Fact]:
    facts: list[Fact] = []
    seen: set[str] = set()
    for chunk in chunks:
        for fragment in _SENTENCES.split(chunk.content):
            sentence = fragment.strip()
            if not 16 <= len(sentence) <= 220 or sentence.startswith(("#", "```", "|")):
                continue
            definition = _DEFINITION.match(sentence)
            if definition:
                cue, term = definition.groups()
                start = definition.start(2) + len(term) - len(term.lstrip())
                end = definition.end(2) - len(term) + len(term.rstrip())
            else:
                candidates = list(_WORD.finditer(sentence, 5))
                if not candidates:
                    continue
                term_match = min(
                    candidates, key=lambda match: abs(match.start() - len(sentence) // 2)
                )
                start, end = term_match.span()
                cue = sentence[:16].rstrip()
            key = normalize_answer(sentence)
            if key in seen or not sentence[start:end].strip():
                continue
            seen.add(key)
            facts.append(
                Fact(
                    QuizSource(chunk_index=chunk.chunk_index, excerpt=sentence),
                    cue.strip(),
                    start,
                    end,
                )
            )
    return facts


def generate_questions(chunks: list[Chunk], config: QuizCreate) -> list[StoredQuestion]:
    facts = _facts(chunks)
    _RANDOM.shuffle(facts)
    terms = {normalize_answer(fact.answer): fact.answer for fact in facts}
    if len(facts) < config.choice + config.blank + config.short or (
        config.choice and len(terms) < 4
    ):
        raise ApiError(ErrorCode.STATE_NOT_ALLOWED, "资料正文不足，请减少题量或更换资料")

    questions: list[StoredQuestion] = []
    requested: tuple[tuple[QuestionKind, int], ...] = (
        ("choice", config.choice),
        ("blank", config.blank),
        ("short", config.short),
    )
    kinds = [kind for kind, count in requested for _ in range(count)]
    for kind, fact in zip(kinds, facts[: len(kinds)], strict=True):
        excerpt = fact.source.excerpt
        options: list[str] = []
        reference = fact.answer
        prompt = fact.cloze
        if kind == "choice":
            candidates = [term for key, term in terms.items() if key != normalize_answer(reference)]
            options = [reference, *_RANDOM.sample(candidates, 3)]
            _RANDOM.shuffle(options)
        elif kind == "short":
            prompt = f"围绕「{fact.cue}」用自己的话概括资料中的一个要点。"
            reference = excerpt
        questions.append(
            StoredQuestion(
                kind=kind, prompt=prompt, options=options, reference=reference, source=fact.source
            )
        )
    return questions
