# Proposal: 2026-12-01-assistant-mcp

## Why

课程第 5 课（提示词、AI 技能与流式会话）与第 6 课（MCP 与工具接入）要求把第 4 课的
「检索即回答」升级为「智能体 + 技能路由 + 流式生成 + 外部工具」的完整解题助手链路。
仓库现状：`/api/v1/sessions` 仍是 501 占位，无智能体/技能/消息模型，无 LLM 生成集成，
无 MCP 宿主能力。本变更落地这两课的全部功能要求，同时保住三条硬约束
（跨班一律 404、班级标识只取自会话、密钥不入库不进镜像不进前端）。

课件与仓库规约的冲突已逐项向需求方确认，裁决如下（详见 design.md §2）：

1. 检索落空：**按课件仍作答**（剥掉全部 `[n]`、`citations=[]`），取代 bootstrap 变更
   assistant 能力 AS-08 的固定拒答；偏差与受影响用例在 design.md 登记。
2. 认证：**Cookie + Bearer 双支持**。Cookie 会话保持原样；新增 HS256 Bearer 令牌，
   角色与班级仍只从服务端用户行/会话行读取。
3. 协议与命名：**按仓库**（统一信封、ULID 主键、`/api/v1`、越权 404 不用 403），
   课件的行为逻辑（路由计分、SSE 事件、绑定校验、调用循环）在仓库协议内实现。
4. MCP 工具循环需要多次生成调用，超出 06 §1「一次提问最多 1 次生成」的默认值，
   理由与上限闸门写在 design.md §5（该节即规范要求的书面说明）。

## What Changes

- **数据层**：新增 `tutor_agents`、`skills`、`tutor_agent_skills`、`tutor_agent_materials`、
  `sessions`、`messages`、`ask_logs`、`mcp_servers`、`mcp_tools`、`mcp_tool_calls` 十张表
  与对应 Alembic 迁移；数据字典同步补条目。
- **认证**：`core/security.py` 增加 HS256 Bearer 签发/校验（不新增第三方依赖）；
  `get_current_user` 先 Cookie 后 Bearer；`jti` 复用 `auth_sessions` 行实现吊销。
- **智能体与技能**：教师 CRUD + 两份绑定（技能/材料）；技能以单一纯文本文件提交，
  服务端解析中文键元数据；词法计分路由（1 分/词、小写折叠、同分取编号小者、至多 1 个）。
- **流式会话**：`POST /api/v1/sessions/{id}/messages` 以 SSE 返回
  `meta → delta×n → done`（失败补 `error`）；上下文固定末尾 6 条 × 500 字；
  检索限定绑定材料前 4 条 × 800 字；提示词模板 `answer_v1.md` / `cite_v1.md` 随版本入库。
- **LLM 集成**：`integrations/llm.py` OpenAI 兼容流式生成，20s 超时、仅 5xx/超时重试 1 次。
- **MCP**：仓库根新增 `mcp-server/` 子项目（JSON-RPC 2.0，`POST /mcp` + `/health`，
  `MCP_AUTH_TOKEN` 认证，`formula_hint` / `unit_convert` 两个只给提示的工具），
  compose 一并构建；宿主侧登记/连接/断开/列工具/调用记录（本班最近 50 条）；
  技能工具引用 `工具名@服务器名` 四项校验；调用循环设轮次与累计次数上限，超限优雅降级；
  结果先过指令式句式检查与截断再作工具消息；`meta.tool_calls` 先于正文。
- **前端**：`/ask` 流式问答页（fetch 解帧）、会话列表、教师侧智能体/技能/MCP 管理页。
- **评测**：`backend/tests/eval/cases.jsonl` 20 条（必答 10 + 必拒 10），`make eval` 20/20。

## Impact

- 受影响能力：`identity`（新增 Bearer）、新增 `agent-skills` / `assistant-stream` / `mcp-tools`；
  bootstrap 变更 `assistant` 能力的 AS-01/AS-04/AS-08 行为被本变更取代（未归档，直接以本变更为准）。
- 受影响代码：`backend/app/{core,models,schemas,repositories,services,api,integrations}`、
  `backend/migrations/`、`frontend/src/`、`docker-compose.yml`、`.env.example`、
  `docs/data-dictionary.md`、`docs/specs/02`（错误码表补 1504）。
- 新增配置键：`SESSION_TTL_SECONDS`、`LLM_TEMPERATURE`、`LLM_MAX_TOKENS`、
  `ASSISTANT_*`（上下文/检索/标题）、`MCP_*`（上限/超时/截断/审计条数）、`MCP_AUTH_TOKEN`（仅 mcp-server）。
- 门禁文件（Makefile / .githooks / AGENTS.md / .cursor/rules）不改；
  `make check` 全部子项必须绿，`make eval` 必须 20/20。
- 安全面：MCP 令牌只存服务端库列与 `Authorization` 头，响应只回 `has_auth` 布尔；
  工具返回按不可信数据处理，只进用户消息侧数据位。