# 正式录屏验证记录

录制环境为倪光辉在 Windows 上运行的 Docker Compose，录制时间为 2026-12-07，验收提交 `743428705ea79b16f0fd6b061069bba67efb8f77`，Web 端口 8088。证据由组员提供的 `演示视频/运行记录.zip` 整理，下面链接指向归档日志。[环境](recording-20261207/environment.txt) · [终端转录摘录](recording-20261207/transcript-excerpt.txt)

## 录屏中的命令顺序

复跑前按 [README](../README.md) 配置 `.env`、启动 Docker Compose，并按 [CI 工作流](../.github/workflows/check.yml) 准备独立 PostgreSQL 测试库、锁定依赖和门禁工具。以下为从仓库根目录执行的 Bash 写法。`8088` 对应录制环境，复跑时可改为自己的 `WEB_PORT`。录制采用 PowerShell 调用 Docker，原始输出见 [终端转录摘录](recording-20261207/transcript-excerpt.txt)。

| 顺序 | 验证 | 实际结果与日志 |
| --- | --- | --- |
| 1 | `git rev-parse HEAD`、`git status --short`、`docker compose ps`、`curl -fsS http://localhost:8088/health` | 提交号匹配，状态为 `ok`，退出 0。[终端摘录](recording-20261207/transcript-excerpt.txt) |
| 2 | `BASE_URL=http://localhost:8088 python scripts/verify_lesson34.py` | 28/28，退出 0。录制时在 API 容器中以 `BASE_URL=http://web` 执行同一脚本。[接口日志](recording-20261207/lesson34.txt) |
| 3 | `make check` | 退出 0，后端 230 项、前端 54 项。迁移往返、Gitleaks、分层、规约及门禁摘要通过。E2E 目标因没有用例空跑。[完整日志](recording-20261207/make-check.txt) · [退出码](recording-20261207/make-check-exit-code.txt) |
| 4 | `cd backend && python -m pytest -v -p no:cacheprovider tests/unit/test_concurrency_guards.py tests/api/classes/test_join.py tests/api/quiz_attempts/test_post.py` | 12/12，覆盖并发冲突、回滚、幂等判分和练习归属。[风险日志](recording-20261207/risk-tests.txt) · [JUnit](recording-20261207/risk-tests.xml) |
| 5 | 依次对以下四套变更运行 `make spec-validate CHANGE=变更名` | 四个 OpenSpec `--strict` 与规约结构检查通过。[规约日志](recording-20261207/extra-specs.txt) |
| 6 | 仓储层事务静态检查，命令见下 | 0 处仓储层提交或回滚。录制时使用 PowerShell `Select-String`。[静态扫描](recording-20261207/transaction-static.txt) |

第 5 步可在仓库根目录直接复制执行：

```bash
make spec-validate CHANGE=2026-12-01-assistant-mcp &&
make spec-validate CHANGE=2026-12-02-quiz-progress &&
make spec-validate CHANGE=2026-12-02-quiz-review-filter &&
make spec-validate CHANGE=2026-12-02-material-chunk-pages
```

第 6 步的 Git Bash 等价命令：

```bash
git grep -nE '\b(commit|rollback)[[:space:]]*\(' -- backend/app/repositories/ | wc -l
```

## 门禁先红后绿

PR #1 的 `95d2a2e` 首轮 CI 在「依赖漏洞扫描」失败，退出 1。审计发现 `dnspython 2.9.0` 的 CVE-2026-128089。提交 `42b8bda` 把版本锁到修复版 `2.9.2`，第二轮 CI 成功。KNmuku 批准后，合并提交 `1ec0ea0` 的主干 CI 也成功。公开分支列表标记 `main` 为受保护分支。基线 `7434287` 的 CI 仍在单独一步运行 `pip-audit -r backend/requirements.lock` 和 `cd frontend && npm audit --omit=dev --audit-level=high`，此步骤位于 CI，录屏展示的是 `make check`。

[首轮失败](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/46564265571/job/142359154972) · [版本修订](https://github.com/NANASHIdl/CampusClaw-TeamVibe/commit/42b8bda) · [复跑成功](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/46565117726/job/142362005700) · [组员批准](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/1#pullrequestreview-6126019883) · [合并后运行](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/46592410624/job/142453222334) · [受保护主干](https://github.com/NANASHIdl/CampusClaw-TeamVibe/branches) · [基线 CI](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/47060624266)

## 视频内容与证据边界

成片为 2 分 48.53 秒。开头到约 1:03 为版本、健康、接口、门禁和专项检查，随后展示教师上传入库、学生登录检索并打开出处。约 1:43–2:04 展示六题进度，约 2:26–2:44 展示错题空态、简答筛选与刷新后保留 4/4。片中的 11 个章节对应这一条录制流程。

正式录制版本的自动浏览器 E2E 目标空跑。收尾分支另补了样例演示 Playwright 用例，本地验证通过后仍需在新 PR 中运行 CI。长讲义分页有本机真实浏览器证据，正式录屏使用的是单切片讲义。MCP 容器复验用确定性模型替身通过，正式模型上游的成功推理与工具审计仍需复验。性能、覆盖率和执行计划测量在录制之后完成，分别归档在 [性能基线](bench.md) 和 [覆盖率](coverage.md)。

## 录屏测试截图

截图取自 2026-12-07 的正式录屏，验收版本 `7434287`。每张图截取对应时间点的终端结果，附有同一跑次的文字日志。

**00:13 · 真实接口 28/28**。跨班资料与不存在的资料都返回 404，关键词、向量与混合检索均有结果记录。[实机接口日志](recording-20261207/lesson34.txt)

![真实接口脚本显示跨班 404、三模式检索和合计 28/28 通过](recording-20261207/screenshots/lesson34-28-of-28.png)

**00:33 · 后端 230 项、迁移往返**。终端显示后端测试通过、无模型漂移，并记录迁移降级与重新升级。[门禁日志](recording-20261207/make-check.txt)

![后端 230 项通过，Alembic 检查、降级和重新升级的终端输出](recording-20261207/screenshots/backend-230-and-migrations.png)

**00:38 · 前端 54 项**。Vitest 的 10 个文件、54 项测试通过，终端同时显示该版本的 E2E 目标空跑。[门禁日志](recording-20261207/make-check.txt)

![Vitest 显示 54 项通过，后续 E2E 目标提示没有用例](recording-20261207/screenshots/frontend-54-and-e2e-status.png)

**00:42 · `make check` 退出码 0**。终端保留了文档检查、门禁摘要检查和最终退出码。[门禁退出码](recording-20261207/make-check-exit-code.txt)

![make check 全部通过并退出 0 的终端输出](recording-20261207/screenshots/make-check-exit-0.png)

**00:50 · 风险重点用例 12/12**。可见并发冲突、入班权限、判分和练习归属的用例名及通过状态。[专项测试日志](recording-20261207/risk-tests.txt)

![并发、权限和讲义自测风险相关的 12 项测试全部通过](recording-20261207/screenshots/risk-tests-12-passed.png)
