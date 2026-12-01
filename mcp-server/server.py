"""第 6 课演示 MCP 服务器：JSON-RPC 2.0 over HTTP，单入口 POST /mcp + GET /health。

只暴露 tools 能力。两个工具与「解题引导」口径一致：formula_hint 只给步骤提示不给
最终答案；unit_convert 只做单位换算不解题。令牌从环境变量 MCP_AUTH_TOKEN 逐请求读取
（轮换不必重启），不进日志、不进响应体（AGENTS.md §1.3）。

依赖复用 backend/requirements.lock（fastapi/uvicorn 已在其中），不新增依赖。
"""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("mcp-demo")

app = FastAPI(title="campus-mcp-demo", docs_url=None, redoc_url=None, openapi_url=None)

PROTOCOL_VERSION = "2024-11-05"

FORMULA_HINT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"query": {"type": "string", "description": "学生卡住的那一步的描述"}},
    "required": ["query"],
}
UNIT_CONVERT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "value": {"type": "number", "description": "待换算的数值"},
        "from_unit": {"type": "string", "description": "源单位，如 m/km/cm/mm/kg/g/t/h/min/s"},
        "to_unit": {"type": "string", "description": "目标单位，须与源单位同量纲"},
    },
    "required": ["value", "from_unit", "to_unit"],
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "formula_hint",
        "description": (
            "按学生卡住的那一步给出公式或步骤提示，不给出最终数值答案。"
            "适用于解方程、分数运算、面积与应用题的思路引导；不用于直接求答案。"
        ),
        "inputSchema": FORMULA_HINT_SCHEMA,
    },
    {
        "name": "unit_convert",
        "description": (
            "单位换算：长度 m/km/cm/mm、质量 kg/g/t、时间 h/min/s。"
            "只换算单位，不解题；源与目标单位必须同量纲。"
        ),
        "inputSchema": UNIT_CONVERT_SCHEMA,
    },
]

_HINTS: list[tuple[tuple[str, ...], str]] = [
    (("去括号", "括号"), "去括号时：括号前的系数要乘到括号内每一项，符号不要漏变。"),
    (("通分", "分数", "分母"), "分母不同的分数先通分再加减：分母取最小公倍数，分子同步扩大。"),
    (("移项",), "移项要变号：把项从等号一边移到另一边时，加减号互换。"),
    (("未知数", "设", "方程"), "先设所求量为 x，再按题目里的相等关系列出方程，最后才解。"),
    (("面积", "周长"), "先写出图形的面积或周长公式，再代入已知量；注意单位保持一致。"),
    (("行程", "速度", "相遇"), "行程问题先画线段图：路程 = 速度 × 时间，相遇问题两段路程相加。"),
]

_UNITS: dict[str, tuple[str, float]] = {
    "km": ("length", 1000.0),
    "m": ("length", 1.0),
    "cm": ("length", 0.01),
    "mm": ("length", 0.001),
    "t": ("mass", 1000.0),
    "kg": ("mass", 1.0),
    "g": ("mass", 0.001),
    "h": ("time", 3600.0),
    "min": ("time", 60.0),
    "s": ("time", 1.0),
}


def _rpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _rpc_result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _check_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> str | None:
    """按 inputSchema 校验必填与类型，返回可读原因；通过返回 None。"""
    properties: dict[str, Any] = schema.get("properties", {})
    for key in schema.get("required", []):
        if key not in arguments:
            return f"缺少必填参数 {key}"
    type_map = {"string": str, "number": (int, float), "integer": int, "boolean": bool}
    for key, value in arguments.items():
        spec = properties.get(key)
        if spec is None:
            return f"未定义的参数 {key}"
        expected = type_map.get(spec.get("type", ""))
        if expected is not None and not isinstance(value, expected):
            return f"参数 {key} 类型应为 {spec['type']}"
    return None


def _formula_hint(arguments: dict[str, Any]) -> tuple[str, bool]:
    query = arguments["query"]
    for keywords, hint in _HINTS:
        if any(word in query for word in keywords):
            return hint, False
    return (
        "先弄清题目求什么、已知什么，再想哪个公式能把它们连起来。"
        "本工具只给步骤提示，不给最终答案。",
        False,
    )


def _unit_convert(arguments: dict[str, Any]) -> tuple[str, bool]:
    value = arguments["value"]
    from_unit = arguments["from_unit"]
    to_unit = arguments["to_unit"]
    source = _UNITS.get(from_unit)
    target = _UNITS.get(to_unit)
    if source is None or target is None:
        return f"不支持的单位：{from_unit} 或 {to_unit}（支持 m/km/cm/mm/kg/g/t/h/min/s）", True
    if source[0] != target[0]:
        return f"量纲不一致：{from_unit} 与 {to_unit} 不能互换", True
    converted = value * source[1] / target[1]
    return f"{value:g} {from_unit} = {converted:g} {to_unit}", False


_DISPATCH = {"formula_hint": _formula_hint, "unit_convert": _unit_convert}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/mcp")
async def mcp_endpoint(request: Request) -> JSONResponse:
    token = os.environ.get("MCP_AUTH_TOKEN", "")
    authorization = request.headers.get("Authorization", "")
    if not token or authorization != f"Bearer {token}":
        return JSONResponse(
            _rpc_error(None, -32001, "鉴权失败：令牌缺失或不正确"), status_code=401
        )

    try:
        body = await request.json()
    except ValueError:
        return JSONResponse(_rpc_error(None, -32700, "解析错误：请求体不是合法 JSON"))

    if (
        not isinstance(body, dict)
        or body.get("jsonrpc") != "2.0"
        or not isinstance(body.get("method"), str)
        or not isinstance(body.get("id"), (int, str))
    ):
        request_id = body.get("id") if isinstance(body, dict) else None
        return JSONResponse(_rpc_error(request_id, -32600, "非法请求：须含 jsonrpc/id/method"))

    request_id = body["id"]
    method = body["method"]
    params = body.get("params", {})
    if not isinstance(params, dict):
        return JSONResponse(_rpc_error(request_id, -32602, "参数错误：params 须为对象"))

    if method == "initialize":
        capabilities = params.get("capabilities", {})
        if isinstance(capabilities, dict) and capabilities and "tools" not in capabilities:
            return JSONResponse(
                _rpc_error(request_id, -32602, "能力协商失败：本服务器只支持 tools")
            )
        return JSONResponse(
            _rpc_result(
                request_id,
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "campus-mcp-demo", "version": "1.0.0"},
                },
            )
        )

    if method == "tools/list":
        return JSONResponse(_rpc_result(request_id, {"tools": TOOLS}))

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or name not in _DISPATCH:
            return JSONResponse(_rpc_error(request_id, -32602, f"工具不存在：{name}"))
        if not isinstance(arguments, dict):
            return JSONResponse(_rpc_error(request_id, -32602, "参数错误：arguments 须为对象"))
        schema = FORMULA_HINT_SCHEMA if name == "formula_hint" else UNIT_CONVERT_SCHEMA
        reason = _check_arguments(schema, arguments)
        if reason is not None:
            return JSONResponse(_rpc_error(request_id, -32602, f"参数错误：{reason}"))
        text, is_error = _DISPATCH[name](arguments)
        logger.info("mcp_tool_call tool=%s is_error=%s", name, is_error)
        return JSONResponse(
            _rpc_result(
                request_id, {"content": [{"type": "text", "text": text}], "isError": is_error}
            )
        )

    return JSONResponse(_rpc_error(request_id, -32601, f"方法不存在：{method}"))