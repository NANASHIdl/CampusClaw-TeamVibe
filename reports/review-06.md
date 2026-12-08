# 评审记录 06 · SSE 断开与结束状态

- **手段**：Codex 对照 CV-08、CV-12、CV-13 自审 `backend/app/services/assistant/pipeline.py`，在隔离 PostgreSQL 和确定性模型替身下复验，组员在 GitHub 最终签批。
- **对象**：PR #11 初版 `0b02ca2` 的上游任务生命周期，终版 `37aee5c` 的断开清理与慢客户端错误收尾。
- **判据**：客户端退出后等待上游任务结束，错误路径发出终止事件，已发送的正文与持久化内容一致。
- **结果**：初版断开后观察到一个模型任务继续存活，复审又发现慢客户端可能在上游结束后只收到心跳。终版用原场景复验，SSE 发 `1501` 后结束，已发正文带截断标记入库，上游关闭。PR #11 的终版后端 128 项通过，此段回归已随主干接口测试继续执行。

在已按 [README](../README.md) 配置独立 PostgreSQL 测试库的环境运行 `cd backend && python -m pytest -q tests/api/sessions/test_messages.py`。

[原始修改请求](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/11#pullrequestreview-6130301279) · [慢客户端补充评审](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/11#pullrequestreview-6144739749) · [终版批准](https://github.com/NANASHIdl/CampusClaw-TeamVibe/pull/11#pullrequestreview-6146225701)
