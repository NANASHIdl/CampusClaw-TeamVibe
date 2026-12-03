# 评审记录 02 · PR #27（自测答题进度与漏答提示）

## 1. 检查手段

- AI 自审（核对 `MaterialQuiz.vue`、`copy.ts`、`MaterialQuiz.progress.spec.ts`）
- 脚本（GitHub Actions `gate` 与本地 `cd frontend && npm test`、`typecheck`、`lint`、`format:check`）
- 人工确认（在 GitHub PR #27 审核界面逐项核查并提交 `APPROVED`）

## 2. 查了什么

- 变更：`PR #27`（`feat/quiz-progress`），涉及 `frontend/src/views/MaterialQuiz.vue`、`frontend/src/constants/copy.ts`、`frontend/src/views/__tests__/MaterialQuiz.progress.spec.ts`、`docs/specs/01-产品设计规范.md` §5、`openspec/changes/2026-12-02-quiz-progress/`。

## 3. 判据是什么

- `answeredCount` 与提交门禁 `complete` 均以 `trim()` 过滤纯空白输入，不提前计分或暴露答案（`docs/specs/01` §5、QPG-01）。
- 文案收口到 `copy.ts`，无禁用词，无新增持久化存储，接口错误时不展示虚假进度（`docs/specs/01` §4）。
- 变更规模 ≤ 600 行（`docs/specs/08` §2），CI `gate` 与组件单测全绿。

## 4. 结果是什么

- 核查通过：前端净增 94 行（≤ 600），CI `gate` 与前端 40 项测试全部通过。
- **人工确认补充**：在 GitHub 提交 `APPROVED` 评审意见时明确指出 `openspec/changes/2026-12-02-quiz-progress/specs/quiz-progress/spec.md` 中 `QPG-02` 失败路径存在跨功能模板措辞，要求归档前收窄表述。
