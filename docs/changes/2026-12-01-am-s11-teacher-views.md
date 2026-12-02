# 2026-12-01-am-s11-teacher-views

拆分自 `2026-12-01-assistant-mcp`（原 PR #2），第 11/18 片。
对应 tasks.md：4.4（教师页：智能体管理 + 技能管理）。

## 范围

- `frontend/src/views/AgentsView.vue`：智能体 CRUD、启用开关、绑定技能/材料多选；学生只见提示文案。
  - 已并入原 585b419 的分页修复：绑定选择用 `loadAllMaterials()` 逐页取齐（后端单页上限 50，02 §8 越界即 1004），不再一次性请求 page_size=100。
- `frontend/src/views/SkillsView.vue`：技能整份 source 提交/编辑/删除（删除前确认清绑定）。
- `constants/copy.ts`：新增 `nav.agents` / `nav.skills` 与 `agents` / `skills` 两段文案（`ask` 段在 S12）。
- `router/index.ts`：挂 `/agents`、`/skills`（`/ask` 在 S12）。
- `App.vue`：教师角色才显示的两个导航项。

## 验收场景

1. 教师登录 → 导航出现「智能体 / 技能」；学生登录 → 不出现，直连 URL 只见学生提示。
2. 教师新建智能体并绑定技能/材料 → 列表即时刷新；资料超过 50 条时绑定候选仍取齐（无 1004 报错）。
3. 教师提交非法技能 source（缺正文/未定义字段）→ 表单旁展示后端 1001 文案，不落库。
4. 删除技能 → 确认框提示「绑定会一并清除」，确认后列表与智能体绑定同步消失。
5. 班内同名技能提交 → 400 文案展示。

## 测试

- eslint（0 警告）/ vue-tsc / vitest 12 passed / prettier 全绿。
- `layout-check.sh` / `secret-scan.sh` / `docs-lint.sh` 通过。
- 计数行数：437 ≤ 600（不含 migrations）。
- 浏览器实测（原 PR 阶段，localhost:8180）：教师登录 → /agents 绑定弹窗资料全量、无分页报错。

## 回滚

回滚本片提交即可：两页面与路由/导航/文案为纯新增，`/materials`、`/search` 等既有页面不受影响。