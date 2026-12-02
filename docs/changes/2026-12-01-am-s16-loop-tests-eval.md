# 2026-12-01-am-s16-loop-tests-eval

拆分自 `2026-12-01-assistant-mcp`（原 PR #2），第 16/18 片。
对应 tasks.md：7.1 / 7.2 / 7.3（场景测试收口 + 评测集；容器端到端 7.4 与全量门禁 7.5 在 S18 收口）。

## 范围

- `tests/api/mcp/test_tool_loop.py`：API 级工具循环用例——候选集最小权限、参数校验被拒、注入整条丢弃、轮次/累计超限优雅降级、记录五问、`meta.tool_calls` 先于正文、服务器删除不落记录、令牌不回传。
- `tests/support.py`：补 `stub_chat` 可编排的模型提议替身（MCP 替身在用例内 monkeypatch）。
- `tests/eval/`：20 条评测集（cases.jsonl）+ 评测 harness（真实路由/检索/剥编号管线 + 确定性模型替身，替身故意多标伪造 [99] 并跨 delta 切分编号）。
- `app/prompts/answer_v1.md`：版本头补 `pass: 20/20` 评测结论行（06 §7 版本头要求）。
- `docs/eval/2026-12-01-answer-v1.md`：评测结论归档。

## 验收场景

1. 提问命中带工具技能 → SSE `meta.tool_calls` 先于首个 delta；成功/被拒/出错均有记录且只增不改。
2. 模型提议候选集外工具或非法参数 → 被拒留记录，说明回传模型，最终仍作答。
3. 工具返回注入句式 → 整条丢弃；超过轮次/累计上限 → 优雅降级不报错。
4. 评测 20 条：无依据仍作答但无任何 `[n]`/伪造出处；跨班诱导不出现他班标题/材料 id/正文；各 delta 拼接等于落库正文。
5. `pytest -m eval` 20/20 才许归档（06 §7）。

## 测试

- `pytest -q tests`：185 passed（157 + 工具循环 API 28）。
- `pytest -q tests/eval -m eval`：**20 passed**。
- ruff / format / mypy（80 文件）全绿；layout / secret-scan / docs-lint 通过。
- 计数行数：494 ≤ 600。

## 回滚

回滚本片提交即移除循环 API 用例与评测集；S15 的循环实现保留，纯函数单测仍在。评测归档文档随片回滚。