# 2026-12-01 · 修复过期接口用例与 api-migrate 空库顺序

## 一句话

CI 红在两处：骨架期的 stub 用例仍对已实现认证的路由断言 501；`api-migrate` 在空库上先跑
`alembic check` 必然失败。本轮把用例改到现行规约上，并给迁移门禁补上首次 `upgrade head`。

## 改了什么

### 1. 重写过期的 stub 用例（5 条失败用例的根因）

`backend/tests/api/materials/test_get.py` 原来把 5 条路由 lump 在一个参数化用例里断言
501 `1500`。第 3、4 课落地会话认证后，未登录请求在准入层就被拒（401 `1101`），
只有 `/api/v1/sessions` 仍是空壳——而 PC-15 的前置条件本来就是「带有效会话」。

按测试规范「接口用例按 URL 路径分目录」拆开重写：

| 文件 | 判据 |
| --- | --- |
| `tests/api/materials/test_get.py` | 未登录 GET 列表 → 401 `1101`（03 §1 默认拒绝、02 §3 错误码表） |
| `tests/api/me/test_get.py` | ID-08：未登录 GET /me → 401 `1101`，`data=null`，响应体不含用户字段 |
| `tests/api/classes/test_get.py` | 未登录 GET 班级列表 → 401 `1101`（03 §1、02 §3） |
| `tests/api/search/test_get.py` | RT-12：未登录检索 → 401 `1101`，不返回任何命中 |
| `tests/api/sessions/test_get.py` | PC-15：带有效会话 GET /sessions → 501 `1500`「未实现」；另验未登录 → 401 |

PC-15 用例用 `app.dependency_overrides` 替换 `get_current_user` 满足「带有效会话」前置条件，
不依赖真实数据库——测试规范要求断网后单元与接口测试全绿。断言没有放宽：信封四字段、
`request_id` 长度 26、`X-Request-ID` 一致性全部保留。

### 2. Makefile：api-migrate 补首次 upgrade head（门禁文件改动，已经人审）

`alembic check` 的语义是「库已在 head 时比对模型与迁移有无漂移」，库不在 head 直接报
`Target database is not up to date.`。CI 的 postgres 服务每次运行都是空库，原顺序
`check → downgrade -1 → upgrade head` 第一步必红。改为：

```
alembic upgrade head && alembic check && alembic downgrade -1 && alembic upgrade head
```

检查项一个没少，只是把库准备到 check 要求的状态。此改动属门禁文件，已按 AGENTS.md §2
提交项目所有者评审确认（2026-12-01），`.gates.sha256` 已随之重算。

### 3. 依赖漏洞：dnspython 2.9.0 → 2.9.2

PR 首轮 CI 红在「依赖漏洞扫描」：`pip-audit` 检出 dnspython 2.9.0 的 CVE-2026-128089
（2026-11-05 之后新披露，修复版本 2.9.2）。`requirements.lock` 升到 2.9.2 并注明原因。
升级后本机复验：`pip-audit -r backend/requirements.lock` → No known vulnerabilities found；
`npm audit --omit=dev --audit-level=high` → found 0 vulnerabilities；
pytest 33 passed、ruff、mypy 均不受影响。

## 依据哪条规约

- `docs/specs/04-测试规范.md`：用例来源写 Scenario 编号、按 URL 路径分目录、断言要断值
- `openspec/.../specs/identity/spec.md` ID-08、`retrieval/spec.md` RT-12、`platform-core/spec.md` PC-15
- `docs/specs/03-安全开发规范.md` §1 默认拒绝、§9 依赖漏洞扫描
- `AGENTS.md` §2：门禁文件改动人审 + 重算摘要

## 怎么验证（本机实测输出）

环境：uv + CPython 3.12.15 新建 `backend/.venv`，依赖按 `requirements.lock` 安装；
postgres 用与 CI 相同的 `postgres:16-alpine`（campusclaw/campusclaw/campusclaw）临时容器。

| 子项 | 结果 |
| --- | --- |
| `ruff check app tests` | All checks passed |
| `ruff format --check app tests` | 73 files already formatted |
| `mypy app` | Success: no issues found in 52 source files |
| `pytest -q tests` | **33 passed**（原 27 过 5 红；删 5 条过期参数化用例，新增 6 条） |
| alembic `upgrade head → check → downgrade -1 → upgrade head` | 四步全部成功（空库起步） |
| `eslint src` / `vue-tsc --noEmit` / `vitest run` / `prettier --check` | 0 error / 无输出 / 4 passed / 全部符合 |
| layout / secret-scan / spec-lint / docs-lint | 全部通过 |
| `openspec validate 2026-10-28-bootstrap-skeleton --strict` | valid |
| `sha256sum -c .gates.sha256` | 全部匹配 |

本机两处环境差异（不影响 CI，记录备查）：

1. Windows ANSI 代码页为 GBK，alembic CLI 以 `encoding="locale"` 读 `alembic.ini` 的
   UTF-8 中文注释会抛 `UnicodeDecodeError`。本机用程序化 `alembic.config.Config()`
   （不读 ini）执行同一命令序列验证；CI 为 UTF-8 locale，无此问题。
2. 本机未装 make，各子项按 Makefile 里的原命令逐条执行；CI 仍跑完整 `make check`。

## 后续

- CI 转绿后，第 2–5 组任务里尚未落地的接口用例（登录失败锁定、跨班 404 逐字节一致、
  上传边界、检索阈值两侧等）按 tasks.md 逐组补齐——当前接口层只覆盖了未认证路径与空壳。
- 第 6 组（assistant）落地时，`tests/api/sessions/test_get.py` 的 PC-15 用例要随实现
  替换为正式 Scenario 用例。