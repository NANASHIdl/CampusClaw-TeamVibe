# 2026-12-01-am-s07-routing-retrieval

拆分自 `2026-12-01-assistant-mcp` 第 3 组后半，堆叠 PR 第 7 片，base: S06。

## 范围

- tasks 3.1、3.2、3.5、3.6（管线侧）：词法计分路由（1 分/词、小写折叠、同分取小 id、
  至多 1 个技能）、绑定材料内关键词检索 top4 + 学科过滤 + 空正文剔除 + 连续编号、
  五段系统消息组装（资料/工具走数据位、历史 6×500）、`ask_logs` 仓储。

## 验收场景

- 前置：两技能同分；操作：路由；可观测：取 id 较小者且至多 1 个。
- 前置：绑定材料含它班 chunks；操作：检索；可观测：只返回本班绑定材料切片。
- 前置：12 条超长历史；操作：组装；可观测：末尾 6 条、每条 ≤500 字、系统五段齐全。
- 前置：检索落空；操作：组装；可观测：仍生成回答位、citations 空、落 no_hit 日志位。

## 测试

`tests/unit/test_assistant_{routing,retrieval,assembly}.py`；pytest 99 passed；
ruff/mypy/layout/secret-scan/docs-lint 全过。

## 回滚

revert 本提交；无迁移变更。