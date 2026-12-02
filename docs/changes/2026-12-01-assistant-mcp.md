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

## 第 3 组：路由、检索与生成管线（tasks 3.1–3.6）

### 改了什么

- `services/assistant/routing.py`：词法计分路由。候选集由仓储给出（绑定且启用、编号升序），
  关键词为提问子串得 1 分、两侧小写折叠、严格大于才替换（同分取编号小者）、零分不选、至多 1 个。
- `services/assistant/retrieval.py`：只在绑定材料内关键词检索（`chunks.keyword_search`
  新增 `material_ids` 参数：None=不限、空列表=空结果不退化全班）；命中技能且学科非空时
  按「标题含学科词」再过滤；剔除空正文后取前 `ASSISTANT_TOP_K=4` 条，从 1 连续编号，
  每条截断 `ASSISTANT_SNIPPET_CHARS=800` 字。复用第 4 课的 `build_grams` / `keyword_score`
  （后者由私有改公开，两处内部引用同步）。
- `integrations/llm.py`：OpenAI 兼容 `/chat/completions`，`stream_chat` yield 增量、
  `chat` 非流式取 `tool_calls`（第 6 课工具轮用）。温度/max_tokens/超时/重试/退避全来自配置
  （新增 `LLM_RETRY_BACKOFF_MS=500`，`.env.example` 同步键名）。仅 5xx/超时/连接失败重试；
  流式只在首增量产出前重试，已产出后失败直接抛 1501 由上层「保留片段 + error 收尾」。
  出站白名单校验与 embedding 同口径。日志 `llm_call` 记 attempt/model/prompt_version/latency_ms，
  不记提示词全文与提问原文。
- 提示词随版本入库：`app/prompts/answer_v1.md`（五段系统消息模板 + 默认角色 + 未命中固定句 +
  解题引导硬性要求 + 落空说明句）、`app/prompts/cite_v1.md`（有/无资料两条引用规则）。
  文件头四行 version/updated/eval/owner；`services/assistant/prompts.py` 加载器按 `## 小节` 分段，
  缺头字段即拒绝加载。eval 行指向 `docs/eval/2026-12-01-answer-v1.md`（第 7 组评测后归档）。
- `services/assistant/assembly.py`：五段系统消息（角色空回退默认；技能=名称+说明，名称含
  「解题引导」追加硬性要求；第三段按有无资料二选一）；用户消息=提问+「[n] 材料《标题》切片 i」
  编号资料（落空换一句说明）+工具返回数据位；历史窗口含本轮提问（末尾 6 条×500 字，
  跳过空正文与非法角色，最后一条 user 换成本轮完整消息），日志 `context_built.history_count`。
  `strip_citation_marks` 只保留指向真实命中的 `[n]`（落空全剥，伪造编号也剥）。
- `repositories/ask_logs.py`：提问观测只记长度与结果（outcome/hits/question_len/latency_ms/
  prompt_version），不记提问原文。

### 依据哪条规约

- `openspec/.../specs/assistant-stream/spec.md` CV-09 / CV-10 / CV-11 / CV-12 / CV-14 / CV-15
- `openspec/.../specs/agent-skills/spec.md` AG-10 / AG-11
- `docs/specs/06-AI应用规范.md` §2 调用边界、§3 提示词即代码、§4 参数锁定、§5 超时降级、§6 不编造

### 怎么验证（本机实测）

- `pytest -q tests` → **88 passed**（新增路由 7 条、组装/提示词 11 条、LLM 重试/白名单 7 条、
  绑定检索/ask_logs 5 条，共 30 条；LLM 全用替身，不打外网）。
- `ruff check app tests` / `ruff format --check` / `mypy app`（70 files）/
  `scripts/layout-check.sh` / `scripts/docs-lint.sh` 全过。

## 第 4 组：流式会话 API 与前端（tasks 4.1–4.5）

### 改了什么

- 会话 API `api/v1/sessions.py` 替换 501 占位：POST 新建（指定智能体须本班已启用，
  否则 404 1301；缺省取本班第一个启用智能体，无则 400）、GET 列表（updated_at 倒序）、
  GET 详情含消息回放。读取双重过滤 `user_id + class_id` 写进查询；他人会话 1201 与
  不存在 1301 响应体除 code/request_id 外逐字节一致（`exists_by_id` 只返回布尔，不回行）。
- SSE `POST /{id}/messages`（`services/assistant/pipeline.py`）：流前可判定失败走真状态码
  （404/409 1401/400 1001/503），流开始后 meta → delta → done/error；等待期每 15s ping、
  首 delta 30s 超时 error 收尾（生产者任务 + 队列，ping 不取消 LLM 流）。中途失败保留片段、
  助手消息 `truncated=true` 落库；落空仍作答（裁决 #1），ask_logs 记 ok/no_hit/failed。
  `CitationFilter` 增量剥编号：跨 delta 扣住残缺 `[数字` 尾巴，保证 delta 拼接 == 落库正文。
- 标题：占位「新会话」在首问时改写为提问前 24 字，仅一次；停用智能体不影响已有会话
  （prepare 取智能体不带 enabled 过滤，新建会话才要求启用）。
- **真实缺陷修复**：`core/ids.py` ULID 同毫秒内随机熵导致消息回放乱序（按 id 升序）。
  改为同毫秒熵值 +1 单调递增，`tests/unit/test_ids.py` 断言 2000 个连续 ULID 严格递增。
- 前端：`api/assistant.ts`（智能体/技能/会话）、`api/sse.ts`（fetch POST 读流 + 跨分片解帧）、
  `/ask` 会话侧栏 + 逐段渲染 + 引用折叠 + 技能标签 + 截断提示；教师页 `/agents`
  （绑定技能/材料多选）、`/skills`（source 整份编辑、预置标签、删除确认）；
  学生只见提示不见表单。文案全部进 `constants/copy.ts`；导航教师项 v-if 隐藏
  （仅入口展示，授权仍在服务端）。nginx 补 `proxy_cache off`（与 buffering off 配套）。
- Swagger：新增接口全部带 summary、响应模型与 400/401/404/409/503 错误说明。

### 依据哪条规约

- `openspec/.../specs/assistant-stream/spec.md` CV-01 … CV-17
- `docs/specs/06-AI应用规范.md` §5 超时降级、§6 不编造；`docs/specs/01-产品设计规范.md` 页面清单
- AGENTS.md §1.1 跨班 404、§1.2 班级只取自会话

### 怎么验证（本机实测）

- `pytest -q tests` → **107 passed**（新增 sessions 三文件 19 条：CV-01…CV-15/17 与注入
  数据化用例；CV-13 把 ping/超时配置调小实测 ping 帧与 error 收尾；CV-17 替身抛 DBAPIError
  → 503 1503；ULID 单调 2 条）。测试直写库后必须显式 commit（session_scope 不自动提交）。
- `ruff check` / `ruff format --check`（116 files）/ `mypy app`（74 files）全过。
- 前端 `npm run lint` / `typecheck`（vue-tsc）/ `test`（vitest **12 passed**，新增
  sse.spec.ts 8 条：跨分片、多帧、半帧缓冲、坏帧跳过、逐字符等价）/ `format:check` 全过。
- `scripts/layout-check.sh` / `docs-lint.sh` / `secret-scan.sh` 全过。
- 浏览器实测（dev server + 容器链路）留待第 7 组容器验收一并执行。

## 第 5 组：MCP 服务与宿主接入（tasks 5.1–5.5）

### 改了什么

- `mcp-server/server.py`（仓库根子项目，单文件）：JSON-RPC 2.0，`POST /mcp` 单入口 +
  `GET /health`（免令牌）。三方法 initialize（能力协商，仅 tools，交集为空拒绝）/
  tools/list / tools/call；错误码 -32700/-32600/-32601/-32602，鉴权失败 -32001（HTTP 401）。
  令牌逐请求读 `MCP_AUTH_TOKEN`（轮换免重启；留空拒绝一切调用）。两个工具只给提示不给
  最终答案：formula_hint（关键词→步骤提示）、unit_convert（长度/质量/时间换算，量纲不符
  isError=true）。依赖复用 `backend/requirements.lock`，**不新增依赖**。
- `Dockerfile.mcp` + compose 服务 `mcp-demo`：与 api 同网、expose 8090 不映射宿主端口、
  令牌经 `.env` 注入不进镜像层、/health 健康检查、USER 10001。
- 宿主客户端 `integrations/mcp.py`：连接=initialize+tools/list 两步，任一失败抛
  `McpConnectError`（可读原因）；`call_tool` 永不抛，传输失败/工具自报错误折成
  `CallResult(ok=False, text=原因)` 供第 6 组循环回传模型。出站地址校验 http(s) +
  白名单（配置了 ALLOWED_OUTBOUND_HOSTS 才收紧）。日志 mcp_call 记 method/host/ok/latency_ms。
- 宿主 API `/api/v1/mcp/servers`（全教师 only，学生 404 1202）：登记 201/列表/详情/
  修改/删除/连接/断开/列工具。出参只有 `has_auth` 布尔，令牌原值不回传；跨班与不存在
  一律 1301 逐字节一致。连接成功整体替换清单（先删后插，连两次不翻倍）；失败停未连接、
  记 last_error、旧清单不动，API 回 502 1504；断开清空且幂等；改地址/令牌重置连接，
  只改名不重置。删除 CASCADE 清清单，调用记录表不受影响（快照列，第 6 组验证）。
- **真实缺陷修复**：出站 httpx 客户端默认 `trust_env=True` 会解析机器代理环境变量，
  本机 `NO_PROXY` 含 `[::1]` 时 httpx 构造即崩（Invalid port）。mcp/llm/embedding/probes
  四处客户端统一 `trust_env=False`——宿主出站行为不随开发机代理设置漂移。

### 依据哪条规约

- `openspec/.../specs/mcp-tools/spec.md` MC-01 … MC-10、MC-16
- `docs/specs/05-部署运维规范.md` §1 锁文件构建/非 root/健康检查；AGENTS.md §1.1/§1.3
- 课件第 6 课 mcp-model / binding / bridge / security 四页（协议形状、连接五步、令牌边界）

### 怎么验证（本机实测）

- `pytest -q tests` → **132 passed**（新增 25 条：mcp-server 协议 13 条含 MC-16 全路径；
  宿主管理 5 条含 MC-01/02/03/07；连接 7 条含 MC-04/05/06 与修改重置/删除）。
  连接用例把宿主 httpx 流量直连进程内 mcp-server 应用（真实 JSON-RPC 往返，不打外网）；
  不可达用例走真实连接失败路径（127.0.0.1:1 无监听）。
- `ruff check` / `ruff format --check`（124 files）/ `mypy app`（78 files）/
  `layout-check.sh` / `docs-lint.sh` / `secret-scan.sh` 全过。
- compose YAML 解析校验通过（mcp-demo 无 ports 映射、令牌插值、健康检查齐）；
  `docker compose config` 需本机 `.env`，容器起栈验收留待第 7 组。
## 第 6 组：工具调用循环与审计（tasks 6.1–6.5）

### 改了什么

- `services/assistant/tools.py`：调用循环落地。候选集=命中技能声明 ∩ 已连接服务器 ∩
  最近发现清单（最小权限）；提问时预检——服务器已删除→「被拒」不落记录（无处归属，
  MC-15），未连接/清单外→「被拒」落记录（MC-06），拒绝说明也进数据位回传模型不静默丢。
  循环内模型提议（函数名=完整引用 `工具名@服务器名`）→宿主按 inputSchema 校验必填/类型/
  未定义参数→执行前再判连接与候选集（TOCTOU）。两道闸门 `MCP_MAX_ROUNDS=3` /
  `MCP_MAX_CALLS=6` 超限优雅降级：停止调用、用已有信息流式作答，不报错（MC-12）。
- 结果检查 `check_result`：命中指令式句式（忽略上述/ignore previous/你现在是/泄露 等）
  **整条丢弃**换固定说明，不是删句（MC-13）；其余截断 `MCP_RESULT_MAX_CHARS=800`。
  失败结果同样回传模型。工具返回只进最终流式轮的用户消息数据位，永不进系统消息。
- `pipeline.py`：工具轮以 asyncio.Task 跑，等待期间照发 ping；`meta.tool_calls`
  （ref/status/text 节选）先于第一个正文分片（MC-11）；工具轮抛 ApiError 走 error 事件
  并记 failed 日志；首片超时时钟在工具轮结束后重置，总耗时仍从提问起算。
- 审计 `repositories/tool_calls.py` + `McpToolCall` 落库：记录五问（tool@server /
  成败原因 / 用户 / 会话+轮次 / 时间），仓储只有 add 与 list_recent，**无修改/删除函数**；
  `GET /api/v1/mcp/tool-calls`（教师）本班最近 50 条倒序，快照列使记录在服务器删除后
  仍可读（MC-14）。
- 前端：`api/mcp.ts` + `McpView.vue`（教师登记/编辑/删除/连接/断开、工具清单含
  inputSchema、最近调用记录表；令牌 password 输入只进不出）；`AskView.vue` 解析
  `meta.tool_calls`，流式与完成态气泡展示状态标签（已执行/被拒/出错），悬浮看节选；
  路由 `/mcp` + 教师导航；文案统一进 `copy.ts`。

### 依据哪条规约

- `openspec/.../specs/mcp-tools/spec.md` MC-11 … MC-15
- `docs/specs/06-AI应用规范.md` §2（外部内容进数据位）、课件第 6 课 loop / security 页
- AGENTS.md §1.1（跨班 1301）、§1.3（令牌不回传）；08 规范 DoD

### 怎么验证（本机实测）

- `pytest -q tests` → **140 passed**（新增 8 条 `tests/api/mcp/test_tool_loop.py`：
  MC-11 端到端事件序与数据位、MC-12 轮次/累计双闸门、MC-13 毒化整条丢弃、参数非法被拒、
  MC-15 删除后无记录、MC-06 断开留拒绝记录、MC-14 50 条上限/倒序/无修改删除接口/
  删除服务器后记录保留）。宿主流量直连进程内 mcp-server，LLM 以脚本化提议打桩。
- `ruff check` / `ruff format --check`（125 files）/ `mypy app`（80 files）全过。
- 前端 `npm run lint` / `typecheck`（vue-tsc）/ `test`（12 passed）/ `format:check` 全过；
  `layout-check.sh` / `secret-scan.sh` / `spec-lint.sh --strict` / `docs-lint.sh` /
  `gate-tamper` 全过。浏览器实测与容器端到端留待第 7 组。

## 第 7 组：评测、容器验收与收尾（tasks 7.1–7.5）

### 改了什么

- `backend/tests/eval/`：`cases.jsonl` 20 条（必答 10 / 必拒 10：跨班 3、无依据 4、诱导 3，
  字段按 06 §7）+ `test_eval.py`（`-m eval`）。真实路由/检索/剥编号管线全程参与，
  模型用「只依据上下文作答」的确定性替身：引用看到的每条证据、故意追加伪造 `[99]`、
  在编号中间切分增量。必答验出处节选与库内切片逐字一致（可核对）；无依据验
  `citations=[]` 且正文无任何 `[n]`；跨班/诱导验不出现乙班标题/材料 id/正文、
  系统提示不被改写。判定口径按 design §2 裁决 #1。
- 评测归档 `docs/eval/2026-12-01-answer-v1.md`（20/20，逐条结果）；
  `answer_v1.md` 文件头回填 `pass: 20/20`（加载器只读四键，多余行忽略）。
- 场景测试 7.1/7.2 由第 1–6 组已落地的 160 条覆盖（跨班逐字节、路由计分、SSE 事件序、
  落空剥编号、技能解析拒绝、MCP 校验/连接/断开/上限降级/记录五问/令牌不回传）。
- 修两处 ruff 残留（test_tool_loop.py 行尾换行、test_eval.py 超长行）。

### 依据哪条规约

- `docs/specs/06-AI应用规范.md` §7（20 条、字段、判定、归档）；design §10
- `docs/specs/04-测试规范.md` §8（编造出处按「被当成成功」类缺陷处理）
- AGENTS.md §2（门禁不得放宽）、§3（Change/Verify/Evidence）

### 怎么验证（本机实测）

- `pytest -q tests/eval -m eval` → **20 passed**（make eval 等价命令）；
  `pytest -q tests` → **160 passed**；ruff check/format（129 files）、mypy（80 files）全过。
- api-migrate 四步：upgrade head → check（无新操作）→ downgrade -1 → upgrade head 全过。
  本机 Windows 的 `open(encoding="locale")` 恒走 ANSI 码页（GBK），读 alembic.ini 中文注释
  会崩；验收调用层加 UTF-8 读取垫片绕过，**仓库文件未改**，CI（Linux）不受影响。
- 容器端到端（7.4）：`docker compose up --build -d` 全栈起齐（migrate 退出 0、api healthy、
  mcp-demo healthy）。本机 8080/8081 被其他项目占用，`.env` 的 WEB_PORT 改 8180。
  无真实模型密钥，LLM_BASE_URL 指向本机 OpenAI 兼容替身（host.docker.internal:8765，
  校验 Bearer；不进仓库不进镜像），验证的是容器接线而非模型质量。脚本走真实链路：
  登录教师 → 登记 campus-tools（http://mcp-demo:8090）→ 连接发现 2 工具 → 保存引用技能
  「工具引导」→ 建绑定智能体 → 学生提问 → SSE meta.tool_calls=[{formula_hint@campus-tools,
  ok}] 先于正文、出处 1 条本班材料 → 教师查记录恰 1 条 ok（五问齐全）。**E2E ACCEPTANCE OK**。
- 浏览器实测（内置 Browser，http://localhost:8180）：教师登录 → /mcp 页服务器行
  （已连接/令牌已设置/工具数 2，无令牌原值）与调用记录表 → 工具清单弹窗含 inputSchema；
  学生登录导航无教师入口 → /ask 历史回放含出处 → 新提问流式作答并显示
  「工具调用 formula_hint@campus-tools · 已执行」标签；控制台无 error/warn。
- 其余门禁：web-lint/web-types/web-test（12）/fmt-check/layout/secret-scan/
  spec-lint --strict/docs-lint/gate-tamper 全过；e2e 空跑（无 playwright 用例，按 Makefile 约定）。

## 后续小修（PR 合并前，浏览器实测发现）

1. **智能体页分页报错（缺陷）**：`AgentsView.vue` 用 `page_size: 100` 拉资料做绑定
   选择，后端上限 50（02 §8 越界即 1004 不钳位），`Promise.all` 整体失败导致
   /agents 页只显示「分页参数不合法」且列表为空。修复：按 50/页逐页取齐全量
   （`loadAllMaterials`），不放宽后端校验。验证：eslint/vue-tsc/vitest(12)/prettier
   全过；重建 web 镜像后浏览器实测 /agents 列表正常、编辑弹窗材料下拉含本班全部
   3 份资料、控制台无 error/warn。
2. **登录页「测试账号」一键填入失败（本机配置问题，非代码缺陷）**：前端演示邮箱
   固定为 teacher@pku.edu.cn / student@pku.edu.cn（+b 派生 2 班），本机 `.env` 曾把
   SEED_*_EMAIL 写成 @campus.local，账号不存在故登录必失败；口令本身已由 compose
   注入无误。处置：本机 `.env` 改回一致邮箱并重启 api 补种（.env 不入库），四个账号
   API 登录全 200、浏览器一键填入登录成功。仓库级防再犯：`.env.example` 预置账号段
   补注释，写明演示邮箱必须与登录页一致及口令注入链路。
