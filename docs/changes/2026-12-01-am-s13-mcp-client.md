# 2026-12-01-am-s13-mcp-client

拆分自 `2026-12-01-assistant-mcp`（原 PR #2），第 13/18 片。
对应 tasks.md：5.1 / 5.2 / 5.3（演示 MCP 服务、容器接入、宿主 JSON-RPC 客户端与服务层；宿主 API 在 S14）。

## 范围

- `mcp-server/server.py` + `Dockerfile.mcp` + `docker-compose.yml` 的 `mcp-demo` 服务：JSON-RPC 三方法（initialize/tools/list/tools/call）、Bearer 令牌认证（留空拒绝一切调用）、`formula_hint` / `unit_convert` 两工具、`/health` 免认证；与 api 同网不映射宿主端口，健康检查内置。
- `integrations/mcp.py`：JSON-RPC 客户端（超时/错误翻译，出站只在 integrations）。
- `services/mcp.py` + `schemas/mcp.py`：登记/修改/删除/连接/断开/列工具的服务层；连接整体替换工具清单、断开清空、改地址/令牌重置连接；令牌只进不出。
- 测试：`tests/unit/test_mcp_server.py`（进程内 ASGI 协议测试 MC-16）；`tests/support.py` 补 `load_mcp_app` / `TEST_MCP_TOKEN`。

## 验收场景

1. 无令牌/错令牌调 tools/list → JSON-RPC 错误（-32001），正确令牌 → 两个工具清单。
2. tools/call `unit_convert`（如 1 km → m）→ 1000；非法参数 → 结构化错误不崩。
3. `/health` 免认证 200；令牌留空时一切 RPC 拒绝（不是免认证）。
4. 服务层连接成功 → 工具清单整体替换；断开 → 清空；改地址或令牌 → 连接重置。
5. 登记响应与日志中不出现令牌明文（03 §3）。

## 测试

- `pytest -q tests`：132 passed（118 + MCP 协议/服务 14）。
- ruff / format / mypy（77 文件）全绿；layout / secret-scan / docs-lint 通过。
- 计数行数：584 ≤ 600（mcp-server/、Dockerfile.mcp、compose 不计入）。

## 回滚

回滚本片提交并 `docker compose rm -sf mcp-demo`：宿主无 MCP 路由（S14 才挂），既有问答链路不受影响；`mcp_servers` 等表在 S01 已建，回滚不删表。