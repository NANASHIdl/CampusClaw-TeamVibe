# 评审记录 04 · PR #29（长讲义切片分页与失败重试）

## 1. 检查手段

- AI 自审（核对 `MaterialChunks.vue`、`MaterialDetailView.vue`、`MaterialChunks.spec.ts` 与后端 `chunk_page` 契约）
- 脚本（GitHub Actions `gate` 与本地 `cd frontend && npm test`、`typecheck`、`lint`、`format:check`）
- 人工确认（在 GitHub PR #29 核对竞态防护与并发合入并完成审核合并）

## 2. 查了什么

- 变更：`PR #29`（`feat/material-chunk-pages`）及合并前补充提交 `4d907a1`（`MaterialDetailView.vue` 首屏迟到响应防覆盖）。
- 重点核查：翻页是否保持 `MaterialQuiz` 不卸载（保住未提交作答）、快速翻页或切资料时旧请求是否会覆写新正文、越界页码拦截、四状态与纯文本渲染安全。

## 3. 判据是什么

- 分页仅驱动 `MaterialChunks` 内部 `getMaterial(id, next)`，对齐后端 `chunk_page` 与 `CHUNK_PAGE_SIZE = 200`；`chunkCount <= 200` 不渲染分页器（MCPG-01）。
- 每次请求校验 `operation` 自增令牌与 `detail.id === props.materialId`，错误状态清空旧正文并提供重试入口（MCPG-03–05）。
- 不使用 `v-html` 渲染切片正文，所有文案出自 `copy.ts`（`docs/specs/01` §7）。

## 4. 结果是什么

- 核查通过：前端改动 +272 / -16 行（≤ 600），CI `gate` 全绿。
- **人工确认补充**：合入前通过 `4d907a1` 将相同的请求序号与 `materialId` 校验补入父组件 `MaterialDetailView.vue` 首屏 `load()`，并在 `MaterialChunks.spec.ts` 增加两条路由切换迟到响应回归用例。
