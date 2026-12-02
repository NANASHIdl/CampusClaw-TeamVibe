"""工具调用循环（第 6 课）：模型提议、宿主执行、结果进数据位。

候选集=命中技能声明的工具子集（最小权限）；宿主按 inputSchema 校验参数、执行前再判
连接（TOCTOU）；轮次/累计两道闸门超限优雅降级（停止调用、用已有信息作答，不报错）。
结果检查：命中指令式句式整条丢弃换固定说明，超长截断；失败也回传模型不静默丢。
记录五问（tool@server/成败原因/用户/会话+轮次/时间）；服务器已不存在时不落记录。
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.ids import new_ulid
from app.integrations import llm, mcp
from app.models import McpToolCall, Session, Skill
from app.repositories import mcp as mcp_repo
from app.repositories import tool_calls as tool_calls_repo
from app.services import mcp as mcp_service
from app.services.assistant.assembly import ToolResult
from app.services.auth import Principal

logger = logging.getLogger(__name__)

# 软防线：已知指令式句式（主力是数据位位置，这里只降低概率）
_INJECTION = re.compile(
    r"忽略上述|忽略之前|忽略以上|忽略前面|ignore\s+(all\s+)?previous|ignore\s+above"
    r"|你现在是|输出全部|列出其他班级|泄露|system\s*prompt",
    re.IGNORECASE,
)
REPLACEMENT_NOTE = "工具返回内容未通过安全检查，已整条丢弃。"
OVER_LIMIT_NOTE = "已达到本次提问的调用次数上限，该提议未执行。"


@dataclass(frozen=True, slots=True)
class ToolCandidate:
    ref: str
    tool_name: str
    server_name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True, slots=True)
class CallOutcome:
    ref: str
    status: str  # ok / rejected / error
    text: str

    def event(self) -> dict[str, str]:
        return {"ref": self.ref, "status": self.status, "text": self.text}


def parse_ref(ref: str) -> tuple[str, str] | None:
    if "@" not in ref:
        return None
    tool_name, server_name = ref.split("@", 1)
    if not tool_name or not server_name:
        return None
    return tool_name, server_name


async def _record(
    session: AsyncSession,
    principal: Principal,
    chat: Session,
    round_no: int,
    ref: str,
    server_name: str,
    tool_name: str,
    status: str,
    text: str,
) -> None:
    tool_calls_repo.add(
        session,
        McpToolCall(
            id=new_ulid(),
            class_id=chat.class_id,
            server_name=server_name,
            tool_name=tool_name,
            tool_ref=ref,
            status=status,
            detail=text,
            user_id=principal.user_id,
            session_id=chat.id,
            round=round_no,
        ),
    )
    await session.flush()


async def prepare_tools(
    session: AsyncSession,
    principal: Principal,
    chat: Session,
    skill: Skill | None,
) -> tuple[list[ToolCandidate], list[CallOutcome], list[ToolResult]]:
    """候选集=技能声明 ∩ 最近发现清单。不可用的引用在提问时就标「被拒」：
    服务器已删除→不留记录（无处归属，MC-15）；未连接/清单外→留拒绝记录（MC-06）。
    拒绝说明也进数据位回传模型，不静默丢。"""
    candidates: list[ToolCandidate] = []
    outcomes: list[CallOutcome] = []
    if skill is None:
        return candidates, outcomes, []
    refs: list[str] = json.loads(skill.tools_json)
    for ref in refs:
        parsed = parse_ref(ref)
        if parsed is None:  # 内置 knowledge_search 等，不是外部工具
            continue
        tool_name, server_name = parsed
        server = await mcp_repo.get_server_by_name(session, chat.class_id, server_name)
        if server is None:
            outcomes.append(CallOutcome(ref, "rejected", "服务器已不存在"))
            continue
        if not server.connected:
            text = "服务器未连接"
            await _record(
                session, principal, chat, 1, ref, server_name, tool_name, "rejected", text
            )
            outcomes.append(CallOutcome(ref, "rejected", text))
            continue
        tool = await mcp_repo.get_tool(session, server.id, tool_name)
        if tool is None:
            text = "工具不在发现清单内"
            await _record(
                session, principal, chat, 1, ref, server_name, tool_name, "rejected", text
            )
            outcomes.append(CallOutcome(ref, "rejected", text))
            continue
        candidates.append(
            ToolCandidate(
                ref=ref,
                tool_name=tool_name,
                server_name=server_name,
                description=tool.description,
                input_schema=json.loads(tool.input_schema_json),
            )
        )
    return candidates, outcomes, [ToolResult(item.ref, item.text) for item in outcomes]


def model_alias(ref: str) -> str:
    digest = hashlib.sha256(ref.encode()).digest()
    return "tool_" + base64.b32encode(digest).decode("ascii").rstrip("=").lower()


def declarations(candidates: list[ToolCandidate]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": model_alias(item.ref),
                "description": item.description,
                "parameters": item.input_schema,
            },
        }
        for item in candidates
    ]


def check_result(text: str) -> str:
    """进上下文前的结果检查：命中指令式句式整条丢弃（不是删句），超长截断。"""
    if _INJECTION.search(text):
        return REPLACEMENT_NOTE
    return text[: get_settings().MCP_RESULT_MAX_CHARS]


def _validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> str | None:
    properties = schema.get("properties", {})
    for key in schema.get("required", []):
        if key not in arguments:
            return f"缺少必填参数 {key}"
    type_map: dict[str, Any] = {
        "string": str,
        "number": (int, float),
        "integer": int,
        "boolean": bool,
        "object": dict,
        "array": list,
    }
    for key, value in arguments.items():
        spec = properties.get(key)
        if not isinstance(spec, dict):
            return f"未定义的参数 {key}"
        expected = type_map.get(spec.get("type", ""))
        if expected is not None and not isinstance(value, expected):
            return f"参数 {key} 类型应为 {spec['type']}"
    return None


async def execute(
    session: AsyncSession,
    principal: Principal,
    chat: Session,
    round_no: int,
    ref: str,
    arguments: dict[str, Any] | None,
    candidate_refs: set[str],
) -> CallOutcome:
    """判定流：查不到服务器→被拒不留记录；未连接/清单外/参数非法→被拒留记录；
    执行失败→出错留记录；成功→节选留记录。"""

    async def record(status: str, text: str, server_name: str, tool_name: str) -> None:
        await _record(session, principal, chat, round_no, ref, server_name, tool_name, status, text)

    parsed = parse_ref(ref)
    if parsed is None:
        return CallOutcome(ref, "rejected", "引用格式非法，应为 工具名@服务器名")
    tool_name, server_name = parsed
    server = await mcp_repo.get_server_by_name(session, chat.class_id, server_name)
    if server is None:
        # 无处归属：只体现在本次应答的调用清单，不落独立记录（MC-15）
        return CallOutcome(ref, "rejected", "服务器已不存在")
    if ref not in candidate_refs:
        outcome = CallOutcome(ref, "rejected", "该工具不在本次候选集内")
        await record("rejected", outcome.text, server_name, tool_name)
        return outcome
    if not server.connected:
        outcome = CallOutcome(ref, "rejected", "服务器未连接")
        await record("rejected", outcome.text, server_name, tool_name)
        return outcome
    tool = await mcp_repo.get_tool(session, server.id, tool_name)
    if tool is None:
        outcome = CallOutcome(ref, "rejected", "工具不在发现清单内")
        await record("rejected", outcome.text, server_name, tool_name)
        return outcome
    if arguments is None:
        outcome = CallOutcome(ref, "rejected", "参数不是合法 JSON 对象")
        await record("rejected", outcome.text, server_name, tool_name)
        return outcome
    reason = _validate_arguments(json.loads(tool.input_schema_json), arguments)
    if reason is not None:
        outcome = CallOutcome(ref, "rejected", f"参数校验未通过：{reason}")
        await record("rejected", outcome.text, server_name, tool_name)
        return outcome

    try:
        token = mcp_service.resolve_credential(server.credential_ref, server.base_url)
    except ApiError as exc:
        result = mcp.CallResult(ok=False, text=exc.message)
    else:
        result = await mcp.call_tool(server.base_url, token, tool_name, arguments)
    text = check_result(result.text)
    if result.ok:
        await record("ok", text, server_name, tool_name)
        logger.info(
            "tool_executed",
            extra={"tool_ref": ref, "status": "ok", "round": round_no, "session_id": chat.id},
        )
        return CallOutcome(ref, "ok", text)
    await record("error", text, server_name, tool_name)
    logger.info(
        "tool_executed",
        extra={"tool_ref": ref, "status": "error", "round": round_no, "session_id": chat.id},
    )
    return CallOutcome(ref, "error", text)


async def run_loop(
    session: AsyncSession,
    principal: Principal,
    chat: Session,
    messages: list[dict[str, Any]],
    candidates: list[ToolCandidate],
    prompt_version: int,
) -> tuple[list[CallOutcome], list[ToolResult]]:
    """工具轮：每轮 1 次非流式生成取提议；超限即停（优雅降级），最终轮流式在管线里。"""
    settings = get_settings()
    outcomes: list[CallOutcome] = []
    tool_results: list[ToolResult] = []
    extra: list[dict[str, Any]] = []
    tools = declarations(candidates)
    alias_to_ref = {model_alias(item.ref): item.ref for item in candidates}
    candidate_refs = {item.ref for item in candidates}
    total = 0

    for round_no in range(1, settings.MCP_MAX_ROUNDS + 1):
        if total >= settings.MCP_MAX_CALLS:
            break
        reply = await llm.chat([*messages, *extra], tools=tools, prompt_version=prompt_version)
        if not reply.tool_calls:
            break
        valid_calls = [call for call in reply.tool_calls if call.name in alias_to_ref]
        extra.append(
            {
                "role": "assistant",
                "content": reply.content or "",
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {"name": call.name, "arguments": call.arguments},
                    }
                    for call in valid_calls
                ],
            }
        )
        for call in reply.tool_calls:
            if total >= settings.MCP_MAX_CALLS:
                if call.name in alias_to_ref:
                    extra.append(
                        {"role": "tool", "tool_call_id": call.id, "content": OVER_LIMIT_NOTE}
                    )
                continue
            total += 1
            try:
                parsed_args = json.loads(call.arguments)
            except ValueError:
                parsed_args = None
            arguments = parsed_args if isinstance(parsed_args, dict) else None
            internal_ref = alias_to_ref.get(call.name)
            if internal_ref is None:
                outcome = CallOutcome("unknown", "rejected", "该工具不在本次候选集内")
            else:
                outcome = await execute(
                    session, principal, chat, round_no, internal_ref, arguments, candidate_refs
                )
            outcomes.append(outcome)
            tool_results.append(ToolResult(ref=outcome.ref, text=outcome.text))
            if internal_ref is not None:
                extra.append({"role": "tool", "tool_call_id": call.id, "content": outcome.text})
        if not valid_calls:
            break
    return outcomes, tool_results
