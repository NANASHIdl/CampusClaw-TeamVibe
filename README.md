# CampusClaw · TeamVibe

**按班级隔离的课程知识库与解题助手：教师上传本班资料，学生只检索本班资料提问，每条回答都必须带得出出处。**

---

## 当前状态（先读这一段）

项目已交付班内知识库、带出处的流式答疑、智能体与技能管理、MCP 工具调用和讲义自测。登录页提供 11 步样例演示。教师作业批改列在本期规约的范围外。

| 部分 | 状态 | 位置 |
| --- | --- | --- |
| 变更规约（proposal / design / specs / tasks） | ✅ 已入库 | `openspec/changes/2026-10-28-bootstrap-skeleton/` |
| 五类必修 + 三类补充规范（八份文件） | ✅ 已入库 | `docs/specs/` |
| 常驻约束（规则）与按场景流程（技能） | ✅ 已入库 | `AGENTS.md`、`.cursor/rules/`、`skills/` |
| 核查清单、能力↔Scenario 矩阵、验证记录 | ✅ 已入库 | `docs/lesson-07/` |
| 应用骨架（FastAPI + Vue3 可启动的壳） | ✅ 已落地 | `backend/`、`frontend/`、`Dockerfile.api`、`Dockerfile.web`、`docker-compose.yml` |
| 第 3 课：认证、角色、班级隔离、上传入库 | ✅ 已实现 | `backend/app/services/auth.py`、`classroom.py`、`materials.py` |
| 第 4 课：切片、嵌入、三模式检索、出处回溯 | ✅ 已实现 | `backend/app/services/chunking.py`、`retrieval.py`、`ingest.py` |
| 第 5–6 课：流式问答与出处、智能体、技能、MCP | ✅ 已合入 | [助手与 MCP 验证记录](docs/changes/2026-12-01-am-s18-closeout.md) |
| 讲义自测、错题筛选、长讲义切片分页 | ✅ 已合入 | [讲义自测](docs/changes/2026-12-02-lecture-quiz.md)、[资料切片分页](docs/changes/2026-12-02-material-chunk-pages.md) |
| 测试账号一键填入和 11 步样例演示 | ✅ 已合入 | [一键演示](docs/changes/2026-12-03-presentation-entry.md) |
| 当前主干的容器验收与待交接事项 | 已记录 | [开发收尾核验](docs/changes/2026-12-07-development-closeout.md) |
| 骨架标签 `v0.0.1-skeleton` | 待发布 | 需确认骨架提交与对应验收记录 |

`docs/lesson-07/01-checklist.md` 保存骨架阶段的历史验收清单。

## 给谁用、解决什么问题、比现有做法好在哪

| | 内容 |
| --- | --- |
| **给谁用** | 同一门课的一个班：教师（含助教）与学生。教师 1 人维护资料，学生 20–120 人。 |
| **解决什么问题** | 课件、往届题解、课堂补充说明散落在群聊与网盘里，学期中就会失联；学生搜不到「本班」的那一份，通用大模型答课程题会编造公式与页码；教师无法确认某个回答到底引了哪份材料。 |
| **比现有做法好在哪** | ① 隔离在班级这一层，不是全校一把梭——A 班搜不到 B 班的资料，跨班访问与「不存在」返回完全一致的 404；② 每条回答带 `[n]` 引用，点开可定位到具体资料的切片序号；③ 检索没越过阈值就直说「资料中未找到相关内容」，不编造出处。 |

三条能力落到页面的对应关系见 `docs/specs/01-产品设计规范.md` §1。

## 本机怎么跑起来

前置：Docker Desktop 已启动（`docker info` 能返回）。

```bash
# 1. 克隆并进入仓库
git clone https://github.com/NANASHIdl/CampusClaw-TeamVibe.git
cd CampusClaw-TeamVibe

# 2. 配置：只复制键名模板，值填在本机 .env（不进版本库）
cp .env.example .env
#    必填 8 个键的权威清单见 docs/specs/02-后端开发规范.md §7
#    开发/测试环境额外需要 SEED_*（预置账号），生产环境出现 SEED_* 即启动失败
#    SESSION_SECRET 至少 32 字节：
#      python -c "import secrets;print(secrets.token_urlsafe(48))"

# 3. 一条命令起全栈（migrate 会先建表，再起 api / web）
docker compose up --build -d

# 4. 验收：健康检查免认证
curl -s http://localhost:8080/health

# 5. 复现第 3、4 课的判据（28 项，逐条打印 PASS / FAIL）
backend/.venv/Scripts/python.exe scripts/verify_lesson34.py

# 6. 降级判据：停掉向量库后混合检索必须 503 code=1502，关键词模式仍可用
docker compose stop qdrant
backend/.venv/Scripts/python.exe scripts/verify_lesson34.py --expect-qdrant-down
docker compose start qdrant
```

`DATABASE_URL` / `QDRANT_URL` **只对「宿主机直接跑 uvicorn」生效**。容器内这两个地址由
`docker-compose.yml` 直接写成服务名（`db:5432`、`qdrant:6333`），不读 `.env`——
因为 compose 会拿同一个 `.env` 做插值，一旦写成 `${DATABASE_URL}`，容器就会去连自己的
回环地址，表现为 `migrate` 报 `Connect call failed ('127.0.0.1', 5432)`。

**预置账号**（`APP_ENV=dev` 时由 `SEED_*` 自动创建，口令取自 `.env`）：

| 账号 | 邮箱 | 班级 | 角色 |
| --- | --- | --- | --- |
| 张老师 | `SEED_TEACHER_EMAIL` | 1 班 | 教师 |
| 李明 | `SEED_STUDENT_EMAIL` | 1 班 | 学生 |
| 王老师 | `SEED_TEACHER_EMAIL` + `+b` | 2 班 | 教师 |
| 王芳 | `SEED_STUDENT_EMAIL` + `+b` | 2 班 | 学生 |

两个班各预置 3 份 `.md` 讲义，标题刻意不重名——「跨班不可见」要能当场分辨取到的是哪一班。

**嵌入**：`EMBEDDING_BASE_URL` 留空时使用离线确定性嵌入（字符二元组哈希，256 维），
不需要任何外部服务与密钥；填上则走 OpenAI 兼容的 `/embeddings`。两种情况下业务代码、
阈值与接口都不变。

- 入口：`http://localhost:8080`（端口取自 `.env` 的 `WEB_PORT`）
- 健康检查：`GET /health`，返回版本、时间、`db` / `qdrant` / `llm` 三项依赖连通状态
- 门禁：`make check`（14 项），任一子项非零退出码即未通过
- 只跑文档与规约相关的门禁：`make check-docs`（5 项）
- 不装 Docker 只跑后端：`cd backend && pip install -r requirements.lock && pytest -q tests`
- 只跑前端：`cd frontend && npm ci && npx vitest run`（类型检查 `npx vue-tsc --noEmit`）
- 只跑样例演示浏览器验收：`cd frontend && npm ci && npx playwright install chromium && npx playwright test`。Linux 缺少浏览器系统依赖时使用 `npx playwright install --with-deps chromium`。

密钥只放在各人本机的 `.env`：不进代码、不进镜像层、不进前端产物、不进版本历史。轮换步骤见 `docs/specs/03-安全开发规范.md` §3。

## 本地测试账号

在本机 `.env` 设置 `VITE_SHOW_DEMO_ACCOUNTS=true` 并重建 Web 镜像。打开登录页，点击任一测试账号，首次选择项目根目录的本机 `.env` 后，页面会同时填入该账号的邮箱和口令。口令只保留在当前页面内存，点击登录时仍由服务端校验。

点击登录页测试账号区的「开始功能演示」即可通过样例讲义体验教师和学生视角。每步做完后会停留，按「下一步」继续。演示数据只在页面内存，退出后回到登录页。

## 讲义自测

打开本班已入库的资料详情，在「讲义自测」中选择单选、填空和简答题的数量。客观题提交后获得成绩，简答题可对照参考答案自评，每题均展示资料出处。在同一结果页刷新可恢复本次成绩。答题时显示已完成题数与漏答提示，纯空白输入不计入完成数。

### 资料切片分页

学生和教师在资料详情切换每页 200 条的切片；翻页独立加载，不卸载自测；失败可重试，过期请求不覆盖当前资料。

## 目录

```
.
├── AGENTS.md                    # 常驻约束：三条硬约束 + 门禁 + 提交与评审（每次会话都读）
├── CLAUDE.md                    # 指向 AGENTS.md 的一行指针
├── .env.example                 # 只有键名
├── Makefile                     # 门禁入口
├── .cursor/rules/*.mdc          # 按 glob 生效的规则文件（改到对应目录才读）
├── skills/<name>/SKILL.md       # 按场景执行的流程（补测试、发版本、跑评测、数据变更、评审）
├── openspec/
│   ├── project.md               # 项目上下文约定
│   └── changes/2026-10-28-bootstrap-skeleton/
│       ├── proposal.md          # 为什么做、边界在哪
│       ├── design.md            # 选型与取舍
│       ├── tasks.md             # 可执行清单（骨架排最前）
│       └── specs/<能力>/spec.md # 六条能力，逐条 Requirement + Scenario
├── docs/
│   ├── specs/                   # 八份规范文件（01–08）
│   ├── data-dictionary.md       # 数据字典（唯一处）
│   ├── changes/                 # 变更说明与验证记录
│   └── lesson-07/               # 本课交付：核查清单、能力矩阵、验证与评审记录
├── backend/                     # FastAPI：app/{api,services,repositories,models,schemas,core,integrations}
│   ├── app/main.py              # 装配顺序 Settings → 日志 → 中间件 → 异常处理器 → 路由
│   ├── app/api/v1/health.py     # /health、/health/live、/health/ready（免认证，不走信封）
│   ├── migrations/              # Alembic 数据库迁移
│   └── tests/                   # pytest 单元测试、接口测试与助手评测
├── frontend/                    # Vue3 + Element Plus + Vite
│   ├── src/styles/tokens.scss   # 间距 8/16/24/32、字号 14/16/20、Element Plus 变量覆盖
│   └── nginx.conf               # 反代 /api/ 与 /health 到 api:8000，不服务 uploads/
├── Dockerfile.api               # 只用 requirements.lock，非 root 运行
├── Dockerfile.web               # node 构建 → nginx 托管
├── docker-compose.yml           # 只有 web 映射宿主端口；api/db/qdrant 不映射
└── .dockerignore                # .env 与版本历史不进镜像层
```

## 文档索引

| 想做什么 | 先读 |
| --- | --- |
| 知道这次做什么、不做什么 | `openspec/changes/2026-10-28-bootstrap-skeleton/proposal.md` |
| 知道为什么这么选型 | `.../design.md` |
| 知道每条能力的确切行为与失败路径 | `.../specs/<能力>/spec.md` |
| 照着把骨架写出来 | `.../tasks.md` 第 1 组 |
| 改前端代码前 | `docs/specs/01-产品设计规范.md`、`.cursor/rules/product.mdc` |
| 改后端代码前 | `docs/specs/02-后端开发规范.md`、`.cursor/rules/backend.mdc` |
| 提交前 | `docs/specs/08-评审与完成定义规范.md`、`docs/lesson-07/01-checklist.md` |

### 自测错题与简答筛选

学生提交后按全部、客观错题、简答题筛选结果；保留原题号、出处和原始总分，空集合给出明确提示。

## 团队

CampusClaw · TeamVibe。主干保护规则、评审人与响应时限见 `docs/specs/08-评审与完成定义规范.md`。


### 本地 MCP 凭据与测试数据库

浏览器登录使用会话 Cookie。命令行客户端需要 Bearer 时，在登录请求加 `X-Auth-Mode: bearer`，并使用响应的 `access_token`。两种凭据共用注销，分别执行各自的有效期。

本地演示时，在 `.env` 将 `mcp-demo` 加到 `ALLOWED_OUTBOUND_HOSTS`，并用 `MCP_CREDENTIALS_JSON` 配置名称、允许使用该凭据的完整基础地址和令牌。例如 `{"campus_demo":{"base_url":"http://mcp-demo:8090","token":"<本机演示令牌>"}}`。演示服务的 `MCP_AUTH_TOKEN` 使用同一个本机值。教师在登记页填入 `campus_demo`。旧记录升级后需要重新选择凭据引用并连接。已在旧版本中登记过的密钥应轮换，并按现有备份轮转流程处理历史备份。

接口测试需要独立 PostgreSQL 数据库 `campusclaw_test`。设置 `TEST_DATABASE_URL` 后运行 `make test-api`，测试会为每个用例创建并清理独立 schema。
