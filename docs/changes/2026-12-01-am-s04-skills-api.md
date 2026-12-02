# 2026-12-01-am-s04-skills-api

拆分自 `2026-12-01-assistant-mcp` 第 2 组中段，堆叠 PR 第 4 片，base: S03。

## 范围

- tasks 2.4：技能服务 + API（source 提交、班内同名 400、删除清绑定的服务侧级联）。
- 路由汇总只挂 skills（agents 在 S05）；`tests/support.py` 增技能世界字段。
- 接口用例：test_post / test_get / test_put；test_delete 依赖智能体绑定，随 S05。

## 验收场景

- 前置：教师会话；操作：POST source；可观测：201 且解析字段落库；学生 POST → 404 1202。
- 前置：班内已有同名；操作：再 POST；可观测：400 且文案可读。
- 前置：他班技能 id；操作：GET/PUT；可观测：404 1301 与不存在逐字节一致。

## 测试

pytest 全量绿（本切片 58 passed）；ruff/mypy/layout/secret-scan/docs-lint 全过。

## 回滚

revert 本提交；无迁移变更。