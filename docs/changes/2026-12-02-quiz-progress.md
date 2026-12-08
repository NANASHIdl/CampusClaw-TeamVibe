# 自测答题进度

## 改动与依据
学生答题时显示已完成/总题数和未答提示；空白字符不算作答，不显示答案或提前计分。

依据 docs/specs/01 §4、§5、§9 与本变更 QPG-01–05；按 docs/specs/04 编写组件正常、失败与边界用例。
本次同步 README、产品页面清单和新能力规约；规约文件只登记新场景，不修改既有门禁。无后端、数据字典或模型变更。

## 合并前验证
- OpenSpec 1.15.0 正式工具 "validate --strict" 通过。
- `cd frontend && npm test`：20 项通过（独立分支含原有 15 项）。
- `npm run typecheck`、`npm run lint`、`npm run format:check`、`npm run build` 通过；构建保留现有大包体积提示，未调整阈值。
- 本变更 `spec-lint`、layout、docs-lint、secret-scan 与 `.gates.sha256` 校验通过；本地未装 gitleaks，密钥扫描使用仓库自带规则。
- 定向变异验证：临时改坏关键判断后，对应用例出现断言失败；随后恢复实现并重新通过测试。
- 无新增依赖、配置键、数据结构或服务端变更。完整 `make check`（包括 PostgreSQL 接口/迁移及容器验收）未在本机复跑，需 GitHub CI 与组员继续验证；健康检查因未启动全栈不作通过声明。
- 以已有前端依赖锁执行 `npm ci`，测试使用接口替身，未连接开发/生产数据库。

## 合并后验收

- NANASHIdl 与 swimmingln7 批准 PR #27，合并提交为 `3033afb`。评审要求归档前将 `QPG-02` 收敛到本功能的校验场景。[PR #27](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/27) · [评审记录](../../reports/review-02.md)
- 2026-12-07，Codex 在用户主机上的隔离 Compose 栈和 Chromium 复验 `QPG-01`。生成 6 题后显示 `已完成 0 / 6`，选择一道单选再在填空输入纯空格，进度保持 `已完成 1 / 6`，提交按钮保持禁用。补全作答后显示 `已完成 6 / 6` 并可提交。[本机验收](2026-12-07-development-closeout.md#本轮验收)
- 组员独立设备复验仍需留档，可沿用上述 6 题的操作和判据。

## 回滚与评审
回滚本 PR 的提交即可恢复旧界面，已保存的资料、练习和成绩可保留。
