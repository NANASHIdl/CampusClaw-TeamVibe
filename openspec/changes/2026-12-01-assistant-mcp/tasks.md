# Tasks: 2026-12-01-assistant-mcp

## 1. 骨架扩展：数据层与双认证

- [x] 1.1 模型 `tutor_agents` / `skills` / 两张绑定表（班内唯一约束、级联）
- [x] 1.2 模型 `sessions` / `messages` / `ask_logs`
- [x] 1.3 模型 `mcp_servers` / `mcp_tools` / `mcp_tool_calls`
- [x] 1.4 Alembic 迁移（upgrade/downgrade 完整可逆）
- [x] 1.5 `core/security.py` HS256 Bearer 签发/校验；`services/auth.py` 登录双凭据、jti 吊销
- [x] 1.6 `core/deps.py` 先 Cookie 后 Bearer；角色/班级仍只从服务端读
- [x] 1.7 配置键进 `config.py` 与 `.env.example`；错误码 1504 登记 errors.py 与 02 §3
- [x] 1.8 数据字典补十张表条目
- [x] 1.9 conftest 尊重注入的 DATABASE_URL；建表/清表 fixture

## 2. 智能体与技能管理

- [x] 2.1 技能文件解析器（中文键、限长、重复/未定义字段/缺正文拒绝、工具白名单）
- [x] 2.2 仓储：agents/skills/绑定（归属条件写进查询）
- [x] 2.3 服务 + API：`/api/v1/agents` CRUD + 绑定（教师写、学生只读已启用）
- [x] 2.4 服务 + API：`/api/v1/skills` CRUD（source 提交、班内同名 400、删除清绑定）
- [x] 2.5 预置两份「解题引导」技能（seed_key 幂等，A 班）
- [x] 2.6 工具引用 `工具名@服务器名` 四项校验（第 6 课接通后启用存在/可用/清单三项）

## 3. 路由、检索与生成管线

- [x] 3.1 词法计分路由（候选集、小写折叠、同分取小 id、至多 1 个）
- [x] 3.2 绑定材料内关键词检索 top4 + 学科过滤 + 空正文剔除 + 连续编号
- [x] 3.3 `integrations/llm.py` 流式/非流式生成（超时/重试/退避全来自配置）
- [x] 3.4 提示词 `answer_v1.md` / `cite_v1.md` + 版本头 + 加载器
- [x] 3.5 消息组装（五段系统消息、资料/工具走数据位、历史 6×500）
- [x] 3.6 落空仍作答 + 剥 `[n]` + `ask_logs`

## 4. 流式会话 API 与前端

- [x] 4.1 `/api/v1/sessions` 列表/新建/读取（双重过滤、标题 24 字、停用智能体不影响已有会话）
- [x] 4.2 `POST /{id}/messages` SSE（meta/delta/ping/done/error、首 delta 30s、中途失败 truncated）
- [x] 4.3 前端 `/ask`：fetch POST 解帧、逐段渲染、引用可点开、会话列表
- [x] 4.4 前端教师页：智能体管理（绑定技能/材料）、技能管理（source 编辑）
- [x] 4.5 Swagger 补齐新增接口（summary/响应模型/错误说明）

## 5. MCP 服务与宿主接入

- [x] 5.1 `mcp-server/` 子项目（JSON-RPC 三方法、令牌认证、formula_hint/unit_convert、/health）
- [x] 5.2 Dockerfile + compose 服务 mcp-demo（同网、令牌经 .env、健康检查）
- [x] 5.3 `integrations/mcp.py` JSON-RPC 客户端
- [x] 5.4 宿主 API：登记/修改/删除/连接/断开/列工具（教师 only、令牌不回传、502 1504）
- [x] 5.5 连接整体替换清单；断开清空；修改地址/令牌重置连接

## 6. 工具调用循环与审计

- [x] 6.1 调用循环（候选集最小权限、inputSchema 校验、轮次/累计上限、优雅降级）
- [x] 6.2 结果检查（指令式句式整条丢弃、截断）+ 工具消息回传
- [x] 6.3 `meta.tool_calls` 先于正文；调用记录只增不改（成功/出错/被拒）
- [x] 6.4 `GET /api/v1/mcp/tool-calls` 本班最近 50 条
- [x] 6.5 前端 MCP 管理页 + 对话页工具展示

## 7. 评测、测试与收尾

- [x] 7.1 场景测试：归属/跨班 404 逐字节、路由计分、SSE 事件序、落空剥编号、技能解析拒绝
- [x] 7.2 场景测试：MCP 校验/连接/断开/上限降级/记录五问/令牌不回传
- [x] 7.3 `tests/eval/cases.jsonl` 20 条 + `make eval` 20/20
- [x] 7.4 容器端到端：连接自建服务 → 保存引用技能 → 提问 → 记录一条成功
- [x] 7.5 `make check` 全绿；docs/changes 变更说明；评测结论归档 docs/eval
- [ ] 7.6 评审者复核各 PR 修订提交及 GitHub 门禁，在容器中重跑修订后的端到端流程。
