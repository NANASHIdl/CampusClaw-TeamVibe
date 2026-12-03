# 评审记录 03 · PR #28（按客观错题和简答筛选自测结果）

## 1. 检查手段

- AI 自审（核对 `MaterialQuiz.vue`、`copy.ts`、`MaterialQuiz.filter.spec.ts`）
- 脚本（GitHub Actions `gate` 与本地 `cd frontend && npm test`、`typecheck`、`lint`、`format:check`）
- 人工确认（在 GitHub PR #28 核对筛选边界并完成审核合并）

## 2. 查了什么

- 变更：`PR #28`（`feat/quiz-review-filter`）及合并前补充提交 `8d64fa9`（`QRF-02` 漏答回归测试）。
- 重点核查：切换「全部 / 客观错题 / 简答题」后原题号与题干是否对应、总分是否变化、切换练习是否自动重置筛选、空集合形态及漏答报错时是否隐藏筛选栏。

## 3. 判据是什么

- `reviewMarks` 过滤前保留原始下标并使用 `<li :value="index + 1">`，整体得分与出处不变（QRF-01）。
- 切换 `quiz.id` 时 `watch` 复位 `reviewFilter = 'all'`；无匹配题目使用 `el-empty` 提示（`docs/specs/01` §4）。
- 未完成作答被拒时不得展示结果与筛选控件（QRF-02）。

## 4. 结果是什么

- 核查通过：前端净增 154 / -1 行（≤ 600），CI `gate` 全绿。
- **人工确认补充**：合并前由组员补入提交 `8d64fa9`，把 `QRF-02` 收敛为实际漏答场景并在 `MaterialQuiz.filter.spec.ts` 增加「漏答提交被拒时不渲染筛选器」回归用例。
