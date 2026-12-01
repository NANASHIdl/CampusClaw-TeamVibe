"""生成模型客户端（OpenAI 兼容 /chat/completions）。

参数全部来自配置（06 §4）：温度 0.2、max_tokens 1200、超时 20s、重试 1、退避 500ms。
仅对 5xx / 超时（含连接失败）重试；流式只在首个增量产出前重试，已产出后失败直接上抛，
由调用方决定「保留片段 + error 收尾」。仍失败抛 ApiError(1501)。

日志记 attempt/model/prompt_version/latency_ms，不记提示词全文与提问原文。
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.core.errors import ApiError, ErrorCode

logger = logging.getLogger(__name__)

ChatMessage = dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass(frozen=True, slots=True)
class ChatReply:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)


class _LLMError(Exception):
    def __init__(self, retryable: bool) -> None:
        super().__init__("llm failure")
        self.retryable = retryable


def _endpoint() -> tuple[str, dict[str, str]]:
    settings = get_settings()
    url = settings.LLM_BASE_URL.rstrip("/") + "/chat/completions"
    host = urlparse(url).hostname or ""
    allowed = settings.allowed_outbound_hosts
    if allowed:
        ok = host in allowed
    else:
        ok = host in {
            urlparse(settings.EMBEDDING_BASE_URL).hostname,
            urlparse(settings.LLM_BASE_URL).hostname,
        }
    if not ok:
        raise ApiError(ErrorCode.LLM_UNREACHABLE, "模型服务不在出站白名单内")
    return url, {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {settings.LLM_API_KEY}",
    }


def _payload(messages: Sequence[ChatMessage], *, stream: bool) -> dict[str, object]:
    settings = get_settings()
    return {
        "model": settings.LLM_MODEL,
        "messages": list(messages),
        "temperature": settings.LLM_TEMPERATURE,
        "max_tokens": settings.LLM_MAX_TOKENS,
        "stream": stream,
    }


def _log_call(
    attempt: int, started: float, *, ok: bool, stream: bool, prompt_version: int | None
) -> None:
    settings = get_settings()
    logger.info(
        "llm_call",
        extra={
            "attempt": attempt,
            "model": settings.LLM_MODEL,
            "prompt_version": prompt_version,
            "stream": stream,
            "ok": ok,
            "latency_ms": int((time.monotonic() - started) * 1000),
        },
    )


async def _stream_once(
    url: str, headers: dict[str, str], payload: dict[str, object]
) -> AsyncIterator[str]:
    settings = get_settings()
    try:
        async with (
            httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS, trust_env=False) as client,
            client.stream("POST", url, headers=headers, json=payload) as response,
        ):
            if response.status_code >= 400:
                raise _LLMError(retryable=response.status_code >= 500)
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[len("data:") :].strip()
                if data == "[DONE]":
                    return
                try:
                    chunk = json.loads(data)
                    choices = chunk.get("choices") or []
                    text = (choices[0].get("delta") or {}).get("content") if choices else None
                except (ValueError, AttributeError, IndexError, TypeError):
                    raise _LLMError(retryable=False) from None
                if isinstance(text, str) and text:
                    yield text
    except httpx.HTTPError:
        raise _LLMError(retryable=True) from None


async def stream_chat(
    messages: Sequence[ChatMessage], *, prompt_version: int | None = None
) -> AsyncIterator[str]:
    """yield 文本增量。首增量前可按配置重试；已产出后失败直接抛 1501。"""
    settings = get_settings()
    url, headers = _endpoint()
    payload = _payload(messages, stream=True)
    attempts = settings.LLM_MAX_RETRIES + 1

    for attempt in range(1, attempts + 1):
        started = time.monotonic()
        emitted = False
        try:
            async for text in _stream_once(url, headers, payload):
                emitted = True
                yield text
        except _LLMError as exc:
            _log_call(attempt, started, ok=False, stream=True, prompt_version=prompt_version)
            if emitted or not exc.retryable or attempt == attempts:
                raise ApiError(ErrorCode.LLM_UNREACHABLE) from None
            await asyncio.sleep(settings.LLM_RETRY_BACKOFF_MS / 1000)
            continue
        _log_call(attempt, started, ok=True, stream=True, prompt_version=prompt_version)
        return


async def _chat_once(url: str, headers: dict[str, str], payload: dict[str, object]) -> ChatReply:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(
            timeout=settings.LLM_TIMEOUT_SECONDS, trust_env=False
        ) as client:
            response = await client.post(url, headers=headers, json=payload)
    except httpx.HTTPError:
        raise _LLMError(retryable=True) from None
    if response.status_code >= 400:
        raise _LLMError(retryable=response.status_code >= 500)
    try:
        message = response.json()["choices"][0]["message"]
        content = message.get("content") or ""
        calls = [
            ToolCall(
                id=item["id"],
                name=item["function"]["name"],
                arguments=item["function"]["arguments"],
            )
            for item in message.get("tool_calls") or []
        ]
    except (ValueError, KeyError, IndexError, TypeError):
        raise _LLMError(retryable=False) from None
    return ChatReply(content=content, tool_calls=calls)


async def chat(
    messages: Sequence[ChatMessage],
    *,
    tools: Sequence[dict[str, object]] | None = None,
    prompt_version: int | None = None,
) -> ChatReply:
    """非流式生成，供工具循环使用（第 6 课）；重试语义与流式一致。"""
    settings = get_settings()
    url, headers = _endpoint()
    payload = _payload(messages, stream=False)
    if tools:
        payload["tools"] = list(tools)
    attempts = settings.LLM_MAX_RETRIES + 1

    for attempt in range(1, attempts + 1):
        started = time.monotonic()
        try:
            reply = await _chat_once(url, headers, payload)
        except _LLMError as exc:
            _log_call(attempt, started, ok=False, stream=False, prompt_version=prompt_version)
            if not exc.retryable or attempt == attempts:
                raise ApiError(ErrorCode.LLM_UNREACHABLE) from None
            await asyncio.sleep(settings.LLM_RETRY_BACKOFF_MS / 1000)
            continue
        _log_call(attempt, started, ok=True, stream=False, prompt_version=prompt_version)
        return reply
    raise ApiError(ErrorCode.LLM_UNREACHABLE)
