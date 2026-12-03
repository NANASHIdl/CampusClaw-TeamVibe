# 2026-12-03 · 并发兜底修复与评审/高风险报告补齐

## 改了什么

1. **班级幂等加入并发兜底**（`backend/app/services/classroom.py`）：
   - `join_class` 在提交 `Membership` 时捕获 `IntegrityError`（`uq_memberships_class_user`），`rollback()` 后回查既有成员并统一通过 `_member_class_view` 返回幂等 200 视图，避免并发重复入班触发 500。
2. **资料后台入库原子抢占**（`backend/app/repositories/materials.py`、`backend/app/services/ingest.py`）：
   - 新增 `claim_processing` 条件更新（`WHERE status IN ('pending', 'failed') AND deleted_at IS NULL`），抢占失败时立即退出，避免重复切分与向量写入。
3. **登录失败计数并发加锁**（`backend/app/services/auth.py`、`backend/app/repositories/auth.py`）：
   - `_record_failure` 捕获首条 `LoginAttempt` 并发 `IntegrityError` 后回滚并改用 `with_for_update().execution_options(populate_existing=True)` 锁行递增计数，防止并发首次失败报 500 或丢失计数。
4. **补充单元测试与接口测试**：
   - `backend/tests/unit/test_concurrency_guards.py`（3 条纯内存并发替身用例）。
   - `backend/tests/api/classes/test_join.py`（`POST /api/v1/classes/join` 未登录 401、错码 404 与 `asyncio.gather` 并发幂等 200 用例）。
5. **补齐 `reports/` 评审与高风险三查报告**：
   - `reports/review-01.md`～`review-04.md`（覆盖 PR #25、#27、#28、#29）。
   - `reports/risk-concurrency.md`、`reports/risk-transaction.md`、`reports/risk-authz.md`。

## 依据哪条规约

- `docs/specs/02-后端开发规范.md` §5（事务与回滚）、§6（幂等与并发：不靠「先查再插」、条件更新防竞争）
- `docs/specs/03-安全开发规范.md` §1–2（默认拒绝、逐资源授权）
- `docs/specs/04-测试规范.md` §3–4（失败/边界用例与值断言）
- `AGENTS.md` §1–3（三条硬约束、门禁与证据归档）

## 怎么验证

- 本地门禁与静态检查（本机无运行中的 Docker/PostgreSQL，接口测待 CI PostgreSQL 跑通）：
  - `backend/.venv/Scripts/ruff.exe check app tests`
  - `backend/.venv/Scripts/ruff.exe format --check app tests`
  - `backend/.venv/Scripts/mypy.exe app`
  - `backend/.venv/Scripts/pytest.exe -q tests/unit/test_concurrency_guards.py`
  - `cd frontend && npm test && npm run typecheck && npm run lint && npm run format:check`
  - `bash scripts/layout-check.sh && bash scripts/docs-lint.sh && bash scripts/secret-scan.sh && sha256sum -c .gates.sha256`
- 全量接口测试（含 `tests/api/classes/test_join.py`）与迁移检查由 GitHub Actions `check.yml` 在 PR 上执行。
- 复审修正用 PostgreSQL 16 独立测试库验证。两次入班先同时读到无成员，再触发实际唯一约束，修正后仍均返回 200 且只写一行。登录失败上限设为 1 时，首次失败后正确口令也返回 429/1601。入班、登录和并发定向测试共 14 项通过，Ruff 与 mypy 检查通过。

## 回滚

回滚本 PR 提交即可；未修改数据库结构、依赖锁或受 `.gates.sha256` 保护的门禁文件。
