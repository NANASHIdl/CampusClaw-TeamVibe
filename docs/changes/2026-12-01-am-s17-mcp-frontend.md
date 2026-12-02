# 2026-12-01-am-s17-mcp-frontend

拆分自 `2026-12-01-assistant-mcp`（原 PR #2），第 17/18 片。
对应 tasks.md：6.5（MCP 管理页 + 对话页工具展示；第 6 组至此收口）。

## 范围

- `frontend/src/views/McpView.vue`：教师 MCP 管理页——服务器列表/登记/修改/删除、连接/断开、工具清单查看、最近调用记录（本班 50 条）；令牌输入后不回显。
- `frontend/src/api/mcp.ts`：八接口 + tool-calls 封装。
- `frontend/src/views/AskView.vue`：`meta.tool_calls` 展示（先于正文，成功/被拒/出错三态徽标与说明）。
- `frontend/src/api/assistant.ts`：消息 meta 类型补 tool_calls 字段。
- `constants/copy.ts` / `router/index.ts` / `App.vue`：mcp 文案段、`/mcp` 路由、教师导航项。

## 验收场景

1. 教师登录 → 导航出现「MCP」；登记自建服务（地址 + 令牌）→ 连接 → 工具清单出现 formula_hint / unit_convert。
2. 令牌提交后页面任何位置不回显明文；修改令牌 → 连接状态重置需重连。
3. 断开 → 清单清空；删除服务器 → 调用记录仍保留可查。
4. 学生提问命中带工具技能 → 对话页先显示工具调用徽标再逐字出正文；被拒/出错有说明文案。
5. 学生直连 /mcp → 只见教师专属提示（后端仍 404 兜底）。

## 测试

- eslint（0 警告）/ vue-tsc / vitest 12 passed / prettier 全绿。
- layout / secret-scan / docs-lint 通过。
- 计数行数：533 ≤ 600。
- 浏览器实测（原 PR 阶段，localhost:8180）：教师登录 → MCP 页登记/连接 mcp-demo → 提问触发工具 → 对话页展示调用记录，全链路通过。

## 回滚

回滚本片提交即摘除 /mcp 页面与导航；后端 MCP 接口保留（无前端调用方），对话页回到纯文本流式，不影响问答主链路。