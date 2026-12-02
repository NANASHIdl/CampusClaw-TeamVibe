# 2026-12-01-am-s09-sse-pipeline

拆分自 `2026-12-01-assistant-mcp`（原 PR #2），第 9/18 片。
对应 tasks.md：4.2（SSE 提问；3.5/3.6 的管线落地部分）。

## 范围

- `services/assistant/pipeline.py`：prepare（路由→检索→组装→落 ask_logs）+ 流式正文（剥 `[n]`、落空仍作答、中途失败 truncated、消息落库）。
- `services/assistant/assembly.py`：补流式段的消息组装增量。
- `api/v1/sessions.py`：补入 `POST /{id}/messages` SSE 路由（meta → delta×n → done，等待期 ping，失败 error；首 delta 30s 超时 → 1501）。
- 测试：`tests/api/sessions/test_messages.py` 前半（CV-04…CV-13：事件序、剥编号、落空作答、ping、首 delta 超时、truncated、跨班 404）。上下文窗口/提示词版本等后半用例在 S10。

## 验收场景

1. 学生提问 → SSE 首帧 `meta`（含 citations），随后 `delta`×n，末帧 `done`；正文引用编号被剥除。
2. 检索落空仍作答（带「资料中未找到」声明），不报错。
3. 模型首 delta 超 30s → `error` 帧 `1501`，等待期间有 `ping`。
4. 流中途失败 → 已发内容保留，`done` 帧 `truncated: true`。
5. 他班会话 id 提问 → 404 `1301` 逐字节一致；未登录 → 401 `1101`。

## 测试

- `pytest -q tests`：115 passed（S08 的 106 + 本片 SSE 用例 9）。
- `ruff check` / `ruff format --check` / `mypy app`（74 文件）全绿。
- `layout-check.sh` / `secret-scan.sh` / `docs-lint.sh` 通过。
- 计数行数：572 ≤ 600（不含 migrations）。

## 回滚

回滚本片提交即回到 S08 的 CRUD-only 会话 API；无 schema 变更，`ask_logs`/`messages` 表已在 S01 建立，回滚不丢既有数据。

## 2026-12-02 评审跟进

SSE 通过生产者任务传递终态，正文缓冲区只承载正文。慢读导致队列满时，生产者超时结束后，客户端恢复可继续收到已入队的正文、1501 和流结束。数据库中的正文与已发片段一致，并标记 truncated。新增回归随本片。原模型重试接口用例在 S10 继续运行。
