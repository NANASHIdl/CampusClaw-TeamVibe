# 2026-12-01-am-s03-skill-parse

拆分自 `2026-12-01-assistant-mcp` 第 2 组前半，堆叠 PR 第 3 片，base: S02。

## 范围

- tasks 2.1、2.2（skills/mcp 仓储部分）、2.6（格式校验部分）：技能文件解析器
  （中文键、限长、重复/未定义字段/缺正文拒绝、工具引用格式与白名单）、
  `repositories/skills.py` 与 `repositories/mcp.py`（归属条件写进查询）、
  助手 schema（技能/智能体出入参）。
- 新增 `tests/unit/test_skill_source.py`：解析接受/拒绝矩阵 11 例。
- 补充提交：tasks 2.5 预置两份「解题引导」技能（`services/seed.py`，seed_key 幂等，A 班）。

## 验收场景

- 前置：合法 source；操作：解析；可观测：名称/触发词/工具/启用正确，正文保留。
- 前置：缺空行、缺正文、重复字段、未定义字段、缺必填、启用非是/否、非法工具引用、
  超 8000 字；操作：解析；可观测：均 1001 且文案指明原因。
- 前置：两班同名技能；操作：仓储插入；可观测：班内唯一约束兜底（接口层 S04 复验）。

## 测试

pytest 50 passed（含新增 11 例）；ruff/mypy/layout/secret-scan/docs-lint 全过。

## 回滚

revert 本提交；无迁移变更。