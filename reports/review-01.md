# 评审记录 01 · PR #25（讲义自测后端与数据权限）

## 1. 检查手段

- AI 自审（逐行核对 PR #25 变更代码与规约）
- 脚本（GitHub Actions `gate` 跑通 `make check-docs` 与 `make check`）
- 人工确认（核对四项重点业务与越权隔离约束后签批）

## 2. 查了什么

- 变更：`PR #25`（`讲义自测 1/2 · 出题、判分与数据权限`），涉及 `backend/app/api/v1/quiz_attempts.py`、`services/quizzes.py`、`services/quiz_questions.py`、`repositories/quiz_attempts.py`、`repositories/chunks.py`、`schemas/quiz.py`、`models/quiz.py`、`migrations/versions/202612021100_quiz_attempts.py`、`tests/api/quiz_attempts/test_post.py`。
- 重点核查四条：① 题目是否只来自选定讲义；② 提交前是否隐藏参考答案与出处；③ 跨班或他人能否访问练习；④ 重复提交是否覆盖成绩。

## 3. 判据是什么

- `quizzes.create` 必须通过 `get_material` 与 `chunks.list_by_material(material_id, class_id)` 限定本班未删除且 `ready` 资料（`AGENTS.md` §1.1、`docs/specs/03` §2）。
- 提交前响应模型 `QuizQuestion` 仅暴露 `kind` / `prompt` / `options`，`result` 为 `None`（`specs/lecture-quiz/spec.md` QZ-01）。
- `quiz_attempts.get_owned` 在 SQL `WHERE` 联合过滤 `id`、`class_id`、`created_by` 与 `Material.deleted_at IS NULL`，跨班/他人/删资料统一 404 `1301`（`AGENTS.md` §1.1）。
- `PUT /submission` 加 `FOR UPDATE OF quiz_attempts` 行锁，同答案幂等 200、异答案返回 409 `1401` 不覆盖成绩（QZ-07）。
- `backend/` 排除迁移后的 diff ≤ 600 行（`docs/specs/08` §2）。

## 4. 结果是什么

- 全部四项重点核查通过：非迁移改动 588 行（≤ 600），CI `gate` 通过。
- **人工确认补充**：确认仅极短 16 字非定义句存在 `cue` 接近原文的启发式边界（不泄露参考字段），并在评审后将该批并发与隔离断言纳入团队高风险核查基线（见 `reports/risk-concurrency.md`、`reports/risk-authz.md`）。
