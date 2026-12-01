"""生成客户端的重试/降级语义（CV-11 / CV-12 的客户端部分），全部用替身，不打外网。"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode
from app.integrations import llm

MESSAGES = [{"role": "user", "content": "问题"}]


@pytest.fixture(autouse=True)
def _no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "LLM_RETRY_BACKOFF_MS", 0)


def _fake_stream(
    monkeypatch: pytest.MonkeyPatch, attempts: list[int], script: list[str | bool]
) -> None:
    """script 元素：str=产出一个增量；True=抛可重试失败；False=抛不可重试失败。"""

    async def fake(
        url: str, headers: dict[str, str], payload: dict[str, object]
    ) -> AsyncIterator[str]:
        attempts.append(len(attempts) + 1)
        for item in script:
            if item is True:
                raise llm._LLMError(retryable=True)
            if item is False:
                raise llm._LLMError(retryable=False)
            yield str(item)

    monkeypatch.setattr(llm, "_stream_once", fake)


async def test_stream_retries_before_first_delta(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []
    calls: list[list[str | bool]] = [[True], ["你好", "世界"]]

    async def fake(
        url: str, headers: dict[str, str], payload: dict[str, object]
    ) -> AsyncIterator[str]:
        script = calls[len(attempts)]
        attempts.append(1)
        for item in script:
            if item is True:
                raise llm._LLMError(retryable=True)
            yield str(item)

    monkeypatch.setattr(llm, "_stream_once", fake)
    got = [text async for text in llm.stream_chat(MESSAGES, prompt_version=1)]
    assert got == ["你好", "世界"]
    assert len(attempts) == 2


async def test_stream_no_retry_after_first_delta(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []
    _fake_stream(monkeypatch, attempts, ["片段", True])
    got: list[str] = []
    with pytest.raises(ApiError) as exc:
        async for text in llm.stream_chat(MESSAGES):
            got.append(text)
    assert exc.value.code == ErrorCode.LLM_UNREACHABLE
    assert got == ["片段"]
    assert len(attempts) == 1


async def test_stream_gives_up_after_configured_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []
    _fake_stream(monkeypatch, attempts, [True])
    with pytest.raises(ApiError) as exc:
        async for _ in llm.stream_chat(MESSAGES):
            pass
    assert exc.value.code == ErrorCode.LLM_UNREACHABLE
    assert len(attempts) == get_settings().LLM_MAX_RETRIES + 1 == 2


async def test_stream_non_retryable_fails_immediately(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []
    _fake_stream(monkeypatch, attempts, [False])
    with pytest.raises(ApiError):
        async for _ in llm.stream_chat(MESSAGES):
            pass
    assert len(attempts) == 1


async def test_chat_returns_tool_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(url: str, headers: dict[str, str], payload: dict[str, object]) -> llm.ChatReply:
        assert payload["stream"] is False
        assert payload["tools"] == [{"type": "function"}]
        return llm.ChatReply(
            content="", tool_calls=[llm.ToolCall(id="c1", name="formula_hint", arguments="{}")]
        )

    monkeypatch.setattr(llm, "_chat_once", fake)
    reply = await llm.chat(MESSAGES, tools=[{"type": "function"}])
    assert reply.tool_calls[0].name == "formula_hint"


async def test_chat_retries_then_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []

    async def fake(url: str, headers: dict[str, str], payload: dict[str, object]) -> llm.ChatReply:
        attempts.append(1)
        raise llm._LLMError(retryable=True)

    monkeypatch.setattr(llm, "_chat_once", fake)
    with pytest.raises(ApiError) as exc:
        await llm.chat(MESSAGES)
    assert exc.value.code == ErrorCode.LLM_UNREACHABLE
    assert len(attempts) == 2


async def test_outbound_whitelist_rejects_before_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ALLOWED_OUTBOUND_HOSTS", "example.com")
    with pytest.raises(ApiError) as exc:
        async for _ in llm.stream_chat(MESSAGES):
            pass
    assert exc.value.code == ErrorCode.LLM_UNREACHABLE
    assert "白名单" in exc.value.message
