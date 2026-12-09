# 高风险核查 · 权限与隔离（Authz）

## 1. 检查手段

- AI 自审（核查会话解析 `core/deps.py`、单资源仓储查询及路由准入声明）
- 脚本（`bash scripts/layout-check.sh` 路由准入扫描、`bash scripts/secret-scan.sh` 与接口测试断言）
- 人工确认（核对跨班、同班他人、教师越权、软删除与客户端篡改 `class_id` 的处置一致性）

## 2. 查了什么

- 会话唯一信任源：`core/deps.py::get_current_user`、`require_role`、`services/auth.py`（Cookie 与 Bearer 均只读服务端 `auth_sessions.class_id`）。
- 查询层归属下沉：`repositories/materials.py::get_in_class`、`repositories/chunks.py::list_by_material`、`repositories/quiz_attempts.py::get_owned`、`repositories/classes.py::get_membership`、`repositories/sessions.py`、`repositories/agents.py`、`repositories/skills.py`。
- 附件受控下载与路由准入：`GET /api/v1/materials/{id}/file`、`frontend/nginx.conf` 是否暴露直链。

## 3. 判据是什么

- `AGENTS.md` §1.1–1.2 与 `03` §1–2：所有业务路由均显式声明 `CurrentUser` / `TeacherOnly` / `get_current_user`；单条资源查询在 SQL `WHERE` 同时校验 `id` 与 `class_id`（个人资源另带 `user_id`/`created_by`）；跨班、他人、角色不足与不存在返回逐字节一致的 404 `1301` / `1201` / `1202`（除 `request_id`）。
- 忽略客户端传来的 `?class_id=`、`X-Role` 等声明；`layout-check.sh` 路由准入检查通过。

## 4. 结果是什么

- `bash scripts/layout-check.sh` 通过，确认所有 `api/v1/*.py` 路由均已声明准入。
- `chunks.list_by_material` 与 `quiz_attempts.get_owned` 均在 SQL `WHERE` 带齐 `class_id`（后者同时带 `created_by` 与 `Material.deleted_at IS NULL`）；`materials.resolve_file` 先走 `get_material` 归属校验再读取本地文件。
- **人工确认补充**：核查 `POST /api/v1/classes/join` 时补充 `backend/tests/api/classes/test_join.py` 中的未认证拦截（401 `1101`）与未知入班码拦截（404 `1301`，防枚举班级），作为 `CR-04` / `CR-05` 自动化回归用例。
- 2026-12-07 正式实测中，跨班与不存在的资料均返回 404，响应体除 `request_id` 外一致，修改查询的 `class_id` 不改变检索范围。私有练习和资料删除后的访问限制在重点接口用例中通过。[真实接口日志](recording-20261207/lesson34.txt) · [重点用例](recording-20261207/risk-tests.txt)
