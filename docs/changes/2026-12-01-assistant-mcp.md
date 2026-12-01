# 2026-12-01 · 助手与 MCP（第 5、6 课）

对应 openspec 变更：`openspec/changes/2026-12-01-assistant-mcp/`。
本文随任务组推进逐节补全；每组的验证输出记在对应小节。

## 冲突裁决（课件 vs 仓库规约，均已确认）

| 冲突点 | 裁决 |
| --- | --- |
| 检索落空 | 按课件仍作答：剥掉全部 `[n]`、`citations=[]`，不用固定拒答文案 |
| 认证 | Cookie + Bearer 双支持（HS256，jti=auth_sessions.id，TTL 86400s）；角色/班级仍只从服务端行读 |
| 流程 | 新建 openspec 变更 `2026-12-01-assistant-mcp`（项目所有者授权） |
| 命名 | 表名/路径/信封按仓库规约，行为逻辑按课件 |

## 第 1 组：数据层与双认证（tasks 1.1–1.9）

### 改了什么

- 新模型十张表：`backend/app/models/assistant.py`（tutor_agents / skills / 两张绑定表 /
  sessions / messages / ask_logs）、`backend/app/models/mcp.py`（mcp_servers / mcp_tools /
  mcp_tool_calls）。归属外键、班内唯一约束、级联与 CHECK 全部落在模型与迁移里。
- 迁移 `202612011200_assistant_and_mcp_tables.py`：upgrade 建十表，downgrade 完整可逆。
- Bearer 双凭据：`core/security.py` 手写 HS256 签发/校验（不新增依赖）；
  `services/auth.py` 登录同时下发 Cookie 与 `access_token`，jti 即会话行 id，
  注销删行即同时吊销两种凭据；`core/deps.py` 先 Cookie 后 Bearer，两者皆无 → 401 1101。
- 配置键进 `config.py` 与 `.env.example`（ASSISTANT_* / MCP_* / LLM_TEMPERATURE 等）；
  错误码 1504（MCP 连接失败，HTTP 502）登记 `errors.py` 与 02 §3。
- 数据字典补十张表条目；`auth_sessions.expires_at` 取 Cookie 与 Bearer TTL 的较大者。
- 测试基建：conftest 尊重注入的 `DATABASE_URL`；`db_schema` fixture 用 create_all/drop_all
  （api-test 门禁先于 api-migrate，CI 库此时为空）；`tests/support.py` 两班四账号世界种子。

### 依据哪条规约

- `openspec/.../specs/identity/spec.md` ID-20 … ID-26（双凭据场景）
- `docs/specs/07-数据规范.md` §3 迁移可逆、§6 过期回收；`docs/specs/02-后端开发规范.md` §3 错误码
- `AGENTS.md` §1.2 班级只取自会话、§1.3 密钥不进响应体（Cookie 令牌原值仍不回传）

### 怎么验证（本机实测）

环境：`backend/.venv`（uv + CPython 3.12），临时 postgres 容器 cc-dev-pg（127.0.0.1:55432）。

- 迁移四步：`upgrade head → alembic check（无新操作）→ downgrade -1 → upgrade head` 全过。
- `ruff check app tests` → All checks passed；`mypy app` → 54 files 无问题。
- `pytest -q tests` → **39 passed**（含新增 ID-20/21/22/23/25 与错误口令用例）。
  ID-21 断言三种坏 Bearer 与无凭据基线除 request_id 外逐字节一致。
- 测试基建两处根因修复：模型无 relationship 时 flush 不按外键排序，种子逐层 flush；
  每用例新事件循环，fixture 收尾 `dispose_engine()` 释放绑旧循环的 asyncpg 连接。

## 第 2 组：智能体与技能管理（tasks 2.1–2.6）

### 改了什么

- 技能文件解析器 `services/skill_source.py`：空行分界、五项中文键、`#` 注释忽略；
  缺必填/重复/未定义字段/缺正文/超长/非法工具一律 400 1001，提示指明字段与上限数值。
- 仓储 `repositories/{agents,skills,mcp}.py`：归属条件（id + class_id）写进查询；
  绑定整体替换；路由候选集查询（绑定且启用、编号升序）；MCP 清单整体替换/清空。
- 服务 + API：`/api/v1/agents`（GET 列表/详情、POST 201、PUT 整体替换；教师写、
  学生只读已启用）、`/api/v1/skills`（GET/POST/PUT/DELETE，source 提交，删除 CASCADE 清绑定）。
  班内同名预检查给「同名」提示，唯一约束兜底（IntegrityError → 回滚 → 400）。
- 工具引用四项校验一次落地（格式在解析器；存在/可用/清单三项查 mcp 表，
  服务器未登记按不存在 404，未连接/不在清单 400 可读提示）——表已在第 1 组就位，
  无需等第 6 课接通，接通前任何引用自然被拒。
- 预置两份「解题引导」技能进 `services/seed.py`（课件原文，seed_key 幂等，A 班）。

### 依据哪条规约

- `openspec/.../specs/agent-skills/spec.md` AG-01 … AG-11、SK-01 … SK-06
- `docs/specs/02-后端开发规范.md` §4 校验位置、§5 事务与幂等；AGENTS.md §1.1

### 怎么验证（本机实测）

- `pytest -q tests` → **58 passed**（新增 AG-01…AG-08、SK-01…SK-06 场景用例 19 条）。
- `ruff check app tests` / `mypy app`（63 files）/ `scripts/layout-check.sh` /
  `scripts/docs-lint.sh` 全过。