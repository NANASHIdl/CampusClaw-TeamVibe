# 七类核查清单

核查基线为 `7434287`。正式录屏验证见 [录制记录](verification.md)，2026-12-08 的性能和数据库补测见 [性能与执行计划](bench.md)。

| 类别 | 核查问题 | 手段与判据 | 实际结果与证据 |
| --- | --- | --- | --- |
| 接口入口 | 非法参数、未登录及资源越权是否返回约定状态 | `scripts/verify_lesson34.py` 与 `backend/tests/api/search/test_get.py` 验证非法参数 400、未登录 401、跨班资料 404。 | 正式实机接口 28/28，跨班与不存在的资料响应仅 `request_id` 不同。[接口日志](recording-20261207/lesson34.txt) |
| 业务逻辑 | 出题、判分和重投是否符合场景，迟到响应是否覆写当前资源 | AI 对照 OpenSpec 场景。`backend/tests/api/quiz_attempts/test_post.py` 查同答幂等与异答冲突，`frontend/src/views/__tests__/MaterialChunks.spec.ts` 查分页时序。 | 自测 6 题、客观 4/4、刷新可恢复，筛选保持原题号和出处。重点用例及场景复验通过。[自测评审](review-01.md) · [分页评审](review-04.md) |
| 数据库 | 迁移是否可回滚，关键词检索和切片分页走什么执行计划 | `make api-migrate` 与回滚用例核对迁移往返。`reports/keyword-plan.sql` 在合成数据上检查 `EXPLAIN (ANALYZE, BUFFERS)`。 | 迁移往返通过。10,006 切片下所查的两条计划均走索引，仍需关注索引命中后的正文过滤开销。[迁移日志](recording-20261207/make-check.txt) · [计划实测](bench.md#数据库执行计划) |
| 公共函数 | 空输入和大小边界是否有回归用例 | `backend/tests/unit/test_chunking.py` 等单元用例加 coverage.py 测量。仓库以 Scenario 用例为覆盖要求。 | 后端 230 项通过，语句与分支综合覆盖率 71%。仓库现行规范未设百分比阈值门禁。[测试规范 §7](../docs/specs/04-测试规范.md#7-一键运行与通过判定) · [本机测量](coverage.md) |
| 错误处理 | 依赖失败或流中断时能否按约定结束或降级 | `scripts/verify_lesson34.py --expect-qdrant-down` 与 `backend/tests/api/sessions/test_messages.py`。Qdrant 不可用时混合检索报 503 `1502`、关键词可用，流失败要终止并保留已发内容。 | 本机降级 31/31，SSE 收尾修订经替身复验。正式录屏是正常模式 28/28。[收尾复验](../docs/changes/2026-12-07-development-closeout.md#本轮验收) · [SSE 评审](review-06.md) |
| 安全 | 班级隔离、受控下载、依赖和密钥是否可查 | 越权和输入反例，`make secret-scan` 与 CI 的 `pip-audit`、`npm audit --omit=dev --audit-level=high`。 | 正式录屏 Gitleaks 无发现，基线 CI 通过独立的生产依赖扫描，跨班接口断言通过。[权限核查](risk-authz.md) · [基线 CI](https://github.com/NANASHIdl/CampusClaw-TeamVibe/actions/runs/47060624266) |
| 性能 | 并发关键词检索延迟、吞吐和失败率是多少 | `reports/bench-search.py` 从本机 Web 入口向种子资料检索，20 并发共 1,000 次，采集 P50、P95、每秒成功响应数和失败数。 | P95 223.69 ms，162.14 次/秒，0 失败。该测量是本地基线，CI 尚未配置性能阈值门禁。[性能报告](bench.md) |
