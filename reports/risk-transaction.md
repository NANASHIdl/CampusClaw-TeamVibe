# 高风险核查 · 事务（Transaction）

## 1. 检查手段

- AI 自审（通读 `services/` 与 `repositories/` 事务边界及异常回滚路径）
- 脚本（`git grep -n -E "commit\(|rollback\(" backend/app/repositories/` 与 `bash scripts/layout-check.sh`）
- 人工确认（核对跨存储写入顺序：本地磁盘 / PostgreSQL / Qdrant 与失败清理逻辑）

## 2. 查了什么

- 仓储层是否越权提交：`backend/app/repositories/*.py` 全部文件。
- 业务事务内是否夹带外部调用：`services/ingest.py`、`services/materials.py`、`services/assistant/pipeline.py`、`services/quizzes.py`。
- 异常回滚与跨存储残留：`materials.upload` 磁盘文件回滚、`ingest.process_material` 依赖不可达回退、`quizzes.create` 失败路径不落脏行。

## 3. 判据是什么

- `02` §5：`repositories/` 中 `commit()` / `rollback()` 出现次数为 0；`services/` 打开数据库事务期间不调用 LLM、Embedding、Qdrant 等外部 I/O。
- `layout-check.sh` 全部 13 项通过（SQL 只在 `repositories/`、出站调用只在 `integrations/`）。
- 创建或上传失败时数据库无半截提交，磁盘不留无主文件。

## 4. 结果是什么

- 脚本核查通过：`backend/app/repositories/` 中 0 处 `commit()`/`rollback()`，`bash scripts/layout-check.sh` 全部通过。
- `ingest.py` 严格把文件读取、切分、`embed_texts` 和 `vectorstore.upsert` 放在 `session_scope()` 事务外执行，仅以短事务写切片与更新 `status`；`materials.py` 上传失败会清理已写盘文件并 `rollback()`。
- **人工确认补充**：在排查 `classroom.py::join_class` 与 `auth.py::_record_failure` 时，明确写入「`IntegrityError` 捕获后必须先 `await session.rollback()` 再开启后续查询/重试」的实现约束，并通过 `backend/tests/unit/test_concurrency_guards.py` 断言 `rollback()` 调用次数为 1（已避免 session 进入 `PendingRollbackError` 污染态）。
