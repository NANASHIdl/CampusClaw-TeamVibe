# 2026-12-01-am-s18-closeout

拆分自 `2026-12-01-assistant-mcp`（原 PR #2），第 18/18 片（收尾）。
对应 tasks.md：7.4 / 7.5 收口 + 配置键补齐。

## 范围

- `.env.example`：
  - 补 `LLM_RETRY_BACKOFF_MS` 键名（S06 已进 config.py，示例文件此前遗漏；02 规范要求配置键同步登记）。
  - 预置账号段补注释：本机演示邮箱必须与登录页「测试账号」一致（teacher@pku.edu.cn / student@pku.edu.cn），否则一键填入登录必失败；口令由 compose 作为构建参数注入演示前端。
- `docs/changes/2026-12-01-assistant-mcp.md`：补 G7 评测/收尾记录与「后续小修」节（智能体分页缺陷、登录演示配置问题，均已在 S11 / 本片落地）。
- tasks.md：勾 7.4 / 7.5，全表收口。

## 终态一致性

本片后，`backend/app`、`frontend/src`、`mcp-server/`、`Dockerfile.mcp`、`docker-compose.yml`、`scripts/` 与原分支已验证终态（585b419）**逐字节一致**（`git diff` 为空）；差异仅为拆分新增的单测（test_skill_source / test_tools）与各片证据文档。原分支的容器端到端验收（连接 mcp-demo → 保存引用技能 → 提问 → 记录一条成功）因此对合并后的链同样成立。

## 测试（在本片分支即合并终态上复跑）

- 后端：ruff / format（131 文件）/ mypy（80 文件）全绿；`pytest -q tests` **185 passed**；`pytest -m eval` **20/20**。
- 前端：eslint（0 警告）/ vue-tsc / vitest **12 passed** / prettier 全绿。
- 仓库：layout / secret-scan / docs-lint 通过。
- 计数行数：0（.env.example 与 docs 不计入）。

## 回滚

回滚本片提交仅失去示例键名与收尾文档，不影响任何运行时代码路径。

## 2026-12-02 评审修订与复验

- 依赖栈保留 #3–#20 的原有顺序。仓库工作流为这些目标分支启用原有门禁，另跑本变更的 OpenSpec 校验。接口测试与迁移服务使用独立 `campusclaw_test`，测试每例新建并清理独立 schema。工作流和规约随 PR 交由评审人复核。
- 浏览器登录体不包含凭据；命令行显式启用 Bearer。Cookie 和 Bearer 按各自的有效期失效，共用注销。CV-05 统一返回 1301，创建时必须明确选择可用智能体。
- 技能 CRLF、并发绑定、学科候选范围、资料与工具数据定界、关闭 SSE 后释放上游、总超时、首段期限、EOF 与截断、标题与上下文以及流式前端竞争均有回归验证。
- MCP 连接使用校验过的地址，凭据引用绑定到配置指定的地址。数据库迁移清理旧令牌并断开受影响的服务器，教师重新选择凭据并连接。降级只恢复空列；旧令牌需要轮换，历史备份按现有周期轮转。外部对象存储、向量库和缓存不保存这些 MCP 凭据。
- Windows 本地验证使用隔离 PostgreSQL。后端 `pytest` 215 项，确定性评测 20/20（包含在总数中），ruff、mypy 通过。前端 Vitest 14 项，ESLint、vue-tsc、Prettier 通过。空库迁移、降级和重新升级后无模型漂移。OpenSpec strict、分层、规范、门禁摘要通过。
- 修订后的真实容器端到端和 GitHub 各 PR 门禁依独立跑次记录。已有容器记录对应修订前的版本。

## 2026-12-07 主干容器复验

- 基线 `7434287`。在 Windows 主机以隔离的 Docker Compose 项目从空卷启动，正常时 `/health` 返回 HTTP 200。教师通过凭据引用连接实际 MCP 演示容器，发现 `formula_hint` 与 `unit_convert` 两个工具。
- 以确定性 HTTP 模型替身发出工具调用后，学生问答依次收到 `meta`、`delta`、`done`，出处指向刚入库的合成讲义。教师可查询到与该会话匹配的 1 条成功审计记录。
- 使用本机已配置的模型上游时，问答以 `1501` 结束。任务 7.6 已有修订后容器与 MCP 链路的本机证据，正式模型成功推理以及评审者对修订提交、门禁和完整链路的确认待留档。[本机验收与交接](2026-12-07-development-closeout.md)
