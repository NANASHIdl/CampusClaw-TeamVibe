# 2026-12-01-am-s01-data-models

拆分自 `2026-12-01-assistant-mcp` 第 1 组（原提交 f2b7a94 的前半），堆叠 PR 第 1 片。

## 范围

- tasks 1.1–1.4：`tutor_agents` / `skills` / 两张绑定表、`sessions` / `messages` / `ask_logs`、
  `mcp_servers` / `mcp_tools` / `mcp_tool_calls` 模型与 Alembic 可逆迁移。
- tasks 1.7（配置/错误码部分）、1.8：会话与模型配置键、错误码 1504、数据字典十张表。
- `core/security.py` HS256 签发/校验原语（登录接线在 S02）。

## 验收场景

- 前置：空库；操作：`alembic upgrade head` 两次、`downgrade -1`、再 `upgrade head`；
  可观测：四步均退出 0，`alembic check` 无新操作。
- 前置：两班各建同名技能；操作：插入第二条同名技能；可观测：班内唯一约束拒绝（IntegrityError）。
- 前置：迁移后；操作：按 ID 取他班资源；可观测：仓储归属条件使查询不返回（S03 起接口层复验）。

## 测试

本切片不含新接口用例；跑全量既有 pytest 套件确认模型/迁移不破坏基线，另跑 api-migrate 四步。

## 回滚

revert 本提交即可；数据库侧 `alembic downgrade -1` 回到上一版本（迁移完整可逆）。