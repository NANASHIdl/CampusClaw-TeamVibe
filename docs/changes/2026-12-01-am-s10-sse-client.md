# 2026-12-01-am-s10-sse-client

拆分自 `2026-12-01-assistant-mcp`（原 PR #2），第 10/18 片。
对应 tasks.md：4.3 的客户端基础（SSE 解帧与会话 API 封装；`/ask` 页面在 S12）。

## 范围

- `frontend/src/api/sse.ts`：fetch POST 解帧器（SseParser/parseSseBlock），401/404 翻译成统一文案，无 body 抛网络错误。
- `frontend/src/api/assistant.ts`：会话列表/新建/读取与提问流封装。
- `frontend/src/api/sse.spec.ts`：解帧单测（跨 chunk 帧、多事件、CRLF）。
- `frontend/nginx.conf`：`/api/` 反代加 `proxy_buffering off`（SSE 必需）。
- `backend/tests/api/sessions/test_messages.py`：补齐后半用例（CV-14/CV-15 上下文窗口 6×500 与提示词版本、CV-17 等）。

## 验收场景

1. 解帧器把跨 chunk 的 `event:/data:` 块正确拼成事件（sse.spec.ts 新增用例，vitest 全套 12 passed）。
2. 会话过期时提问 → 抛 `ApiError(1101)`，文案「登录已过期」而非裸 JSON。
3. nginx 反代不缓冲 SSE：delta 逐段到达浏览器（容器验收在 S12 后复测）。
4. 历史超 6 轮×500 字被截断；系统消息带提示词版本头（后端用例断言）。

## 测试

- 后端 `pytest -q tests`：118 passed；ruff / mypy（74 文件）全绿。
- 前端 eslint（0 警告）/ vue-tsc / vitest 12 passed / prettier 全绿。
- `layout-check.sh` / `secret-scan.sh` / `docs-lint.sh` 通过。
- 计数行数：370 ≤ 600（不含 migrations）。

## 回滚

回滚本片提交即可：纯新增前端模块与 nginx 一行配置，无页面引用（`/ask` 在 S12 才接入），不影响既有页面。