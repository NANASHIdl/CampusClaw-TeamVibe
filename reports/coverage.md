# 后端覆盖率测量

2026-12-08，对验收提交 `7434287` 在隔离 Docker 环境中复跑完整后端测试。Python 3.12，PostgreSQL 16.15 独立 `campusclaw_test`，coverage.py 7.10.7，仅统计 `backend/app/`，启用分支统计。

| 指标 | 实测 |
| --- | ---: |
| pytest | 230 项通过，1 条依赖弃用提示，117.92 秒 |
| 语句总数与未覆盖语句 | 4,057 / 1,043 |
| 分支总数与部分覆盖分支 | 802 / 117 |
| coverage.py 语句与分支综合覆盖率 | **71%** |

复跑时在独立 Python 测试环境安装 `backend/requirements.lock`，按 [CI 配置](../.github/workflows/check.yml) 连接专用 PostgreSQL 测试库。然后在仓库根目录执行以下 Bash 命令：

```bash
cd backend
python -m pip install coverage==7.10.7
export COVERAGE_FILE="${TMPDIR:-/tmp}/campusclaw-report.coverage"
python -m coverage run --branch --source=app -m pytest -q -p no:cacheprovider tests
python -m coverage report
```

测量工具只安装于临时测试容器。现行仓库规约用 Scenario 到测试的覆盖作为门禁，覆盖率数值作参考。课程要求的百分比阈值门禁仍有差距，该项测量未出现在 12 月 7 日的录屏中。[测试规范 §7](../docs/specs/04-测试规范.md#7-一键运行与通过判定) · [Scenario 矩阵](../docs/lesson-07/02-capability-scenario-matrix.md)
