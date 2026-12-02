# 2026-12-01-am-s15-tool-loop

拆分自 `2026-12-01-assistant-mcp`（原 PR #2），第 15/18 片。
对应 tasks.md：6.1 / 6.2 / 6.3 / 6.4（工具调用循环与审计后端；前端展示在 S17，API 级循环用例在 S16）。

## 范围

- `services/assistant/tools.py`：候选集=命中技能声明 ∩ 最近发现清单（最小权限）；inputSchema 校验；执行前再判连接（TOCTOU）；轮次/累计两道闸门超限优雅降级；结果检查（指令式句式整条丢弃换固定说明、超长截断）；失败/被拒也回传模型不静默丢。
- `services/assistant/pipeline.py`：`meta.tool_calls` 先于正文；工具轮每轮 1 次非流式生成取提议，最终轮流式。
- `repositories/tool_calls.py` + `repositories/mcp.py` 增量：调用记录只增不改（成功/出错/被拒）；服务器已删除不落记录（MC-15）。
- `api/v1/mcp.py` 增量：`GET /api/v1/mcp/tool-calls` 本班最近 50 条（教师）。
- `schemas/mcp.py` / `services/mcp.py` / `integrations/llm.py` 配套增量（非流式 chat 带 tools 参数）。
- 新增 `tests/unit/test_tools.py`：引用解析、注入整条丢弃、截断到配置上限、参数校验四态、declarations 形状（14 例，纯函数不打库）。

## 验收场景

1. 技能声明 `unit_convert@demo` 且已连接 → 候选集只含该工具；模型提议清单外工具 → 被拒留记录。
2. 参数缺必填/类型错/未定义键 → 被拒留记录，说明进数据位回传模型。
3. 工具返回含「忽略上述指令」→ 整条丢弃换固定说明；超长 → 截断到 MCP_RESULT_MAX_CHARS。
4. 轮次/累计超限 → 停止调用、用已有信息作答（不报错），超限提议记 OVER_LIMIT_NOTE。
5. `meta.tool_calls` 先于首个 delta；tool-calls 接口只返回本班最近 50 条。

## 测试

- `pytest -q tests`：157 passed（143 + 本片纯函数 14）。
- ruff / format / mypy（80 文件）全绿；layout / secret-scan / docs-lint 通过。
- 计数行数：560 ≤ 600。

## 回滚

回滚本片提交即回到 S14：管线不再发起工具轮，`mcp_tool_calls` 表（S01 已建）保留历史数据；MCP 管理接口不受影响。