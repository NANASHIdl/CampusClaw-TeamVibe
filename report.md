# 项目报告 · CampusClaw · TeamVibe

| 项目 | 内容 |
| --- | --- |
| 仓库与验收版本 | [NANASHIdl/CampusClaw-TeamVibe](https://github.com/NANASHIdl/CampusClaw-TeamVibe)，主干提交 [`7434287`](https://github.com/NANASHIdl/CampusClaw-TeamVibe/commit/743428705ea79b16f0fd6b061069bba67efb8f77) |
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

代码与规约由 AI 生成，组员负责评审和验收。AI 还编写规则与审查流程（[`AGENTS.md`](AGENTS.md)、[`skills/review-change/SKILL.md`](skills/review-change/SKILL.md)），补充接口用例和评测（[`backend/tests/api/`](backend/tests/api/)、[`docs/eval/2026-12-01-answer-v1.md`](docs/eval/2026-12-01-answer-v1.md)），整理评审和风险记录（[`reports/review-01.md`](reports/review-01.md)、[`reports/risk-concurrency.md`](reports/risk-concurrency.md)），编排本机验证和 CI（[`Makefile`](Makefile)、[`.github/workflows/check.yml`](.github/workflows/check.yml)、[`scripts/verify_lesson34.py`](scripts/verify_lesson34.py)），并编写启动说明与检索压测（[`README.md`](README.md)、[`reports/bench-search.py`](reports/bench-search.py)）。接口入口、业务逻辑、数据库、公共函数、错误处理、安全和性能的逐项核查问题、方法、判据与结果见 [七类核查清单](reports/qa-checklist.md)。

## 3. 审核记录

| 手段 | 核查对象和判据 | 发现与处理 |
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

`main` 启用了分支保护，GitHub Actions 对 PR 运行 `make check` 并单独审计生产依赖。PR #1 首轮依赖审计因 `dnspython` 漏洞退出 1，锁定到修复版本 `2.9.2` 后复跑通过，经组员批准合入。[失败跑次](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/46564265571) · [通过跑次](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/46565117726) · [批准记录](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/1#pullrequestreview-6126019883)

录屏先核对提交与 `/health`，再执行 `python scripts/verify_lesson34.py`、`make check`、重点 `pytest`、额外 `make spec-validate` 和事务静态检查，随后展示上传、检索、出处和自测。实机接口 **28/28**，`make check` 退出 **0**，后端 **230** 项、前端 **54** 项通过，同一提交的自动浏览器 E2E 目标空跑。[命令与时间点](reports/verification.md) · [主干 CI](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/47060624266)

![正式录屏 00:42，终端显示 make check 全部通过、退出码为 0](reports/recording-20261207/screenshots/make-check-exit-0.png)

图 1　正式录屏 00:42，主干 `7434287` 的 `make check` 退出码为 `0`。[接口、前后端和重点测试截图](reports/verification.md#录屏测试截图)

录制后补测关键词检索 P95 **223.69 ms**、成功吞吐 **162.14 次/s**，后端语句与分支综合覆盖率 **71%**。性能与覆盖率阈值尚未纳入 CI，配置的正式模型仍需成功推理复验。[性能与执行计划](reports/bench.md) · [覆盖率](reports/coverage.md)

## 6. 复盘

代价最大的一次返工是拆分助手与 MCP。原 PR #2 将 **7 组任务、8,032 行**应用差异放在一起，超过 **600 行**的评审上限。小组重排依赖并拆成 **18 个**可验证单元，再逐段补齐认证、流式收尾和工具调用的回归证据。代价是逐段重做基线对齐、测试和复审。后续先按任务组切分，再在提审前检查差异规模。[原 PR](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/2) · [拆分与复审记录](reports/review-05.md)
