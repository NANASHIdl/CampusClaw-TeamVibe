# 项目报告 · CampusClaw · TeamVibe
|  | 内容 |
| --- | --- |
| 项目 | 基于CampusClaw原型的教研智能体系统 |
| 孔文骏 · `NANASHIdl` | 流式答疑、技能与 MCP，负责 `backend/app/services/assistant/`、`mcp-server/` 及并发修订 `4877ab8`。 |
| 刘锦涛 · `swimmingln7` | 讲义自测出题与判分 `191efd3`、资料详情接入 `e64eb13`，以及筛选、分页与助手的评审修订。 |
| 倪光辉 · `KNmuku` | 作答进度 `c18c1b1`、结果筛选 `1ba4848`、切片分页 `27b45a5`，承担独立验收和交付录屏。 |
| 仓库地址 | https://github.com/NANASHIdl/CampusClaw-TeamVibe.git |
| 演示视频下载地址 |https://disk.pku.edu.cn/link/AA6E4C934935D94342A172C42515C36704 文件名：CampusClaw-验证与功能演示-三分钟内中文字幕.mp4 有效期限：2027-01-07 12:32 提取码：l2XN|
| 使用的Harness | OpenAI Codex|
| 支撑记录目录 | 验收与复盘记录 `reports/` |
| 提交日期 | 2026-12-08 |


## 1. 一句话介绍

CampusClaw 帮助高校课程的教师集中维护本班讲义，让学生在本班资料中检索、核对答疑出处和进行讲义自测。[项目说明](README.md)

## 2. AI 写了什么

本组的代码、规约与项目文档初稿由 AI 生成，组员负责评审、定稿和验收。

- **规则与审查流程**记录了班级隔离、密钥管理、代码分层、命名和提交约定，并把规约覆盖、授权、迁移和门禁检查写成可逐项执行的审查流程。[AGENTS.md](AGENTS.md) · [.cursor/rules/backend.mdc](.cursor/rules/backend.mdc) · [.cursor/rules/security.mdc](.cursor/rules/security.mdc) · [.cursor/rules/review.mdc](.cursor/rules/review.mdc) · [skills/review-change/SKILL.md](skills/review-change/SKILL.md)
- **接口用例与问答评测**覆盖非法参数 400、未登录 401、跨班资料 404，以及同一练习重复提交时同答返回 200、异答返回 409。问答评测用确定性模型替身检查出处、无依据和跨班等场景，归档结果为 20/20 通过。[backend/tests/api/](backend/tests/api/) · [backend/tests/api/quiz_attempts/test_post.py](backend/tests/api/quiz_attempts/test_post.py) · [scripts/verify_lesson34.py](scripts/verify_lesson34.py) · [backend/tests/eval/cases.jsonl](backend/tests/eval/cases.jsonl) · [docs/eval/2026-12-01-answer-v1.md](docs/eval/2026-12-01-answer-v1.md)
- **评审记录初稿**整理了讲义自测、作答进度、结果筛选、切片分页、助手与 MCP 拆分和 SSE 收尾的核查对象、判据与复验结果，组员复核后定稿。[reports/review-01.md](reports/review-01.md) · [review-02.md](reports/review-02.md) · [review-03.md](reports/review-03.md) · [review-04.md](reports/review-04.md) · [review-05.md](reports/review-05.md) · [review-06.md](reports/review-06.md)
- **高风险三查记录**写明并发重复入班、唯一键冲突回滚、跨班访问与私有练习的核查方法、通过判据和实测结果。[reports/risk-concurrency.md](reports/risk-concurrency.md) · [reports/risk-transaction.md](reports/risk-transaction.md) · [reports/risk-authz.md](reports/risk-authz.md)
- **压测脚本与报告**记录本机关键词检索在 20 并发、1,000 次请求下的结果，P95 为 **223.69 ms**、成功吞吐为 **162.14 次/秒**、失败 **0 次**。附档记录了 10,006 条切片下关键词候选和切片分页的执行计划。[reports/bench-search.py](reports/bench-search.py) · [reports/bench.md](reports/bench.md) · [reports/keyword-plan.sql](reports/keyword-plan.sql)
- **验证命令与 CI**通过 `make check` 编排前后端测试、静态检查、迁移和密钥扫描，通过 `make check-docs` 单独检查规约和文档。GitHub Actions 对 PR 执行门禁并审计生产依赖，本机脚本经 Web 入口核验接口与向量库降级行为。[Makefile](Makefile) · [.github/workflows/check.yml](.github/workflows/check.yml) · [scripts/verify_lesson34.py](scripts/verify_lesson34.py) · [reports/verification.md](reports/verification.md)
- **启动说明**记录环境配置、Docker Compose 启动、健康检查和本地验证命令。[README.md](README.md)
- **使用的 Harness**为 OpenAI Codex。

接口入口、业务逻辑、数据库、公共函数、错误处理、安全和性能的逐项核查问题、方法、判据与结果见 [七类核查清单](reports/qa-checklist.md)。

## 3. 审核记录

| 手段 | 核查对象 | 处理与记录 |
| --- | --- | --- |
| AI 自审、Git 差异统计 | PR #2 同批变更上限 600 行，锁文件与迁移除外 | 统计为 8,032 行，退回并拆成 18 个变更单元。[review-05.md](reports/review-05.md) |
| AI 自审、本地脚本、组员复审 | PR #11 的 SSE 在断开或终止后应释放模型任务并收尾 | 初版断开后仍有一个上游任务存活，修订后用替身复验收尾与持久化，补入回归。[review-06.md](reports/review-06.md) |
| AI 自审、CI、组员批准 | PR #25 本人本班才可读取练习，重复提交遵循同答幂等、异答冲突 | 权限与提交判据通过，形成接口回归和评审记录。[review-01.md](reports/review-01.md) |
| AI 自审、组件测试、组员确认 | PR #29 切换资料时迟到响应应与当前资料 ID 一致 | 评审后修复详情首屏竞态，新增两条迟到响应回归。[review-04.md](reports/review-04.md) |

## 4. 高风险三查

| 风险 | 手段、判据和结果 |
| --- | --- |
| 并发 | 脚本复跑同一学生并发入班与后台抢占。重复入班返回同一成员结果，抢占失败即退出，冲突回归通过。[risk-concurrency.md](reports/risk-concurrency.md) |
| 事务 | 静态扫描与故障用例检查提交边界和回滚。仓储层提交与回滚调用均为 0，唯一键冲突先回滚再查询，迁移往返成功。[risk-transaction.md](reports/risk-transaction.md) |
| 权限 | 真实接口对比跨班资料与不存在资源，除 `request_id` 外 404 响应一致。篡改班级参数不改变检索范围，私有练习和删除资料反例通过。[risk-authz.md](reports/risk-authz.md) |

命令、结果和原始日志统一见 [实机验证记录](reports/verification.md)。

## 5. 门禁与演示

### 5.1 CI 门禁与“先红后绿”记录

- **分支与门禁策略**：`main` 分支已启用分支保护；GitHub Actions 对每个 PR 自动执行 `make check`，并单独运行生产依赖安全审计。
- **先红后绿实证（PR #1）**：
  - **拦截（红）**：首轮依赖审计检出 `dnspython` 漏洞，退出码为 `1`（[失败跑次](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/46564265571)）。
  - **修复与合入（绿）**：锁定 `dnspython==2.9.2` 后复跑通过（[通过跑次](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/46565117726)），经组员批准合入（[批准记录](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/1#pullrequestreview-6126019883)）。

### 5.2 录屏验证与功能演示

正式录屏按以下顺序现场执行并展示结果（详见 [命令与时间点](reports/verification.md) · [主干 CI](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/47060624266)）：

1. **环境核对**：确认当前提交与 `/health` 服务状态。
2. **验证命令执行**：
   - `python scripts/verify_lesson34.py`：实机接口 **28/28** 通过。
   - `make check`：全量退出码 **`0`**，其中后端 **230** 项、前端 **54** 项通过（注：同一提交的自动浏览器 E2E 目标为空跑）。
   - **专项补充检查**：运行重点 `pytest`、额外 `make spec-validate` 与事务静态检查。
3. **核心功能演示**：登录系统依次操作**资料上传 → 检索 → 回答出处核对 → 讲义自测**。

![正式录屏 00:42，终端显示 make check 全部通过、退出码为 0](reports/recording-20261207/screenshots/make-check-exit-0.png)

> 图 1　正式录屏 `00:42`，主干 `7434287` 执行 `make check` 退出码为 `0`。[接口、前后端和重点测试截图](reports/verification.md#录屏测试截图)

### 5.3 录后补测与待闭环项

- **录屏后补测（非视频内命令）**：
  - **性能基线**：关键词检索 P95 为 **223.69 ms**、成功吞吐 **162.14 次/s**（[性能与执行计划](reports/bench.md)）。
  - **测试覆盖率**：后端语句与分支综合覆盖率 **71%**（[覆盖率](reports/coverage.md)）。
- **尚未闭环项**：上述性能与覆盖率阈值尚未纳入 CI 卡点；配置好的正式外部模型仍需成功推理复验。

## 6. 复盘

代价最大的一次返工是拆分助手与 MCP。原 PR #2 将 **7 组任务、8,032 行**应用差异放在一起，超过 **600 行**的评审上限。小组重排依赖并拆成 **18 个**可验证单元，再逐段补齐认证、流式收尾和工具调用的回归证据。代价是逐段重做基线对齐、测试和复审。后续先按任务组切分，再在提审前检查差异规模。[原 PR](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/2) · [拆分与复审记录](reports/review-05.md)
