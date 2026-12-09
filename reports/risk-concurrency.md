# 高风险核查 · 并发（Concurrency）

## 1. 检查手段

- AI 自审（检索全仓库 `backend/app/` 与 `frontend/src/` 的并发更新、唯一索引与异步竞态控制）
- 脚本（`cd backend && python -m pytest -q tests/unit/test_concurrency_guards.py tests/api/classes/test_join.py`、`cd frontend && npm test`）
- 人工确认（逐条对照 `docs/specs/02` §6 审查高并发写路径与幂等边界）

## 2. 查了什么

- 练习提交并发防覆盖：`PUT /api/v1/quiz-attempts/{id}/submission`（`services/quizzes.py`、`repositories/quiz_attempts.py`）。
- 班级幂等加入并发：`POST /api/v1/classes/join`（`services/classroom.py`）。
- 资料后台入库抢占：`services/ingest.py::process_material` 与 `repositories/materials.py`。
- 登录失败计数并发：`services/auth.py::_record_failure` 与 `repositories/auth.py::get_attempt`。
- 前端长讲义翻页与路由切换竞态：`MaterialChunks.vue` 与 `MaterialDetailView.vue`。

## 3. 判据是什么

- `02` §6：唯一约束兜底不靠「先查再插」，并发撞唯一索引不得抛出 500；状态流转使用条件更新，受影响行数为 0 即视为冲突/已抢占；同一练习并发提交同答案幂等 200、异答案返回 409 `1401`。
- 前端异步请求以递增序号与当前资源 ID 校验丢弃迟到响应。

## 4. 结果是什么

- `quiz-attempts` 提交行锁（`FOR UPDATE OF quiz_attempts`）与前端翻页/路由竞态防护已过关。
- **人工确认发现三处并发隐患并已完成修复与补测**：
  1. **修复规则违背（`classroom.py::join_class`）**：原实现先查 `get_membership` 再插入，未捕获 `uq_memberships_class_user` 唯一索引冲突。已补充 `IntegrityError` 回滚重查逻辑，保证并发重复入班仍幂等返回 200。
  2. **修复条件更新缺失（`ingest.py` / `repositories/materials.py`）**：原实现无条件置 `processing`，新增原子条件更新 `claim_processing`（仅抢占 `pending` / `failed` 且 `affected_rows == 1`），抢占失败即退出。
  3. **修复计数竞态（`auth.py::_record_failure` / `repositories/auth.py`）**：首次失败插入撞 `uq_login_attempts_email_ip` 时回滚并改走 `with_for_update().execution_options(populate_existing=True)` 锁行累加计数。
  4. **新增用例**：补充 `backend/tests/unit/test_concurrency_guards.py` 的 3 条并发单测及 `backend/tests/api/classes/test_join.py` 中的并发入班接口用例。2026-12-07 在隔离 PostgreSQL 的正式录屏中，两组用例均通过。[正式风险用例日志](recording-20261207/risk-tests.txt)
