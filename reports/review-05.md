# 评审记录 05 · 助手与 MCP 的变更范围

- **手段**：2026-12-01 使用 Codex 按 `skills/review-change/SKILL.md` 自审，通过 `git diff --numstat` 统计。
- **对象**：原始 PR #2，基线 `1ec0ea0`，送审提交 `585b419`。
- **判据**：`docs/specs/08-评审与完成定义规范.md` §2 要求单次变更只覆盖一组任务，后端与前端改动合计不超过 600 行，依赖锁及迁移除外。
- **结果**：90 个计入范围的文件新增 7,925 行、删除 107 行，共 8,032 行。任务清单包含第 1–7 组。原 PR 被关闭，依赖链拆成 S01–S18，修订提交逐段重新核对门禁与评审。此处的代价以拆分单元和重新送审次数计，不估算工时。

在已取回这两个提交的仓库根目录执行：

```bash
git diff --numstat 1ec0ea0...585b419 -- backend frontend ':!backend/migrations/**' ':!backend/requirements.lock' ':!frontend/package-lock.json' | awk '{total += $1 + $2} END {print total}'
```

[原始范围评审](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/2#issuecomment-7306368888) · [S18 验收与复验](../docs/changes/2026-12-01-am-s18-closeout.md)
