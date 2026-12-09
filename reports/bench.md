# 性能基线与数据库执行计划

2026-12-08，在 Windows Docker Desktop 的独立 Compose 环境测试提交 `7434287`。Docker Engine 报告 16 个逻辑 CPU、约 7.38 GiB 可用内存，PostgreSQL 16.15。Web 仅绑定本机环回地址，数据库、应用及向量服务均使用本轮临时资源。

## 关键词检索压测

先以 README 的预置学生账号登录，针对种子资料执行关键词 `递归树`。预热 20 次，随后以 20 个并发工作协程各发 50 个请求。每次核验 HTTP 结果、业务码和命中标题，请求经 Nginx、API 到 PostgreSQL。百分位用最近秩法，吞吐按成功响应数除以总用时计算。

| 并发 | 请求 | 失败 | 用时 | P50 | P95 | 成功吞吐 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | 1,000 | 0 | 6.167 s | 102.25 ms | 223.69 ms | 162.14 次/s |

在仓库根目录启动带种子数据的隔离开发栈，激活安装了 `backend/requirements.lock` 的 Python 环境后执行。这里使用 README 的默认 Web 端口，原跑次隔离端口为 18181。

```bash
python reports/bench-search.py --base-url http://127.0.0.1:8080
```

本次是关键词检索的小数据量基线。项目文档的 12 秒告警阈值适用于生成问答接口，关键词检索暂无纳入 CI 的 P95 或吞吐门槛。[运维阈值](../docs/specs/05-部署运维规范.md)

## 数据库执行计划

通过真实 PostgreSQL 连接向两班种子资料各补 5,000 条合成切片，总量为 10,006。检查复刻 `backend/app/repositories/chunks.py` 条件和排序的关键词查询与首屏切片分页，使用 `EXPLAIN (ANALYZE, BUFFERS)`，脚本结束回滚。

| SQL | 执行时间 | 观察到的计划 |
| --- | ---: | --- |
| 本班关键词候选、取前 200 条 | 13.628 ms | `ix_materials_class_created` 与 `ix_chunks_material_id` 索引扫描，随后按正文过滤和增量排序，命中 140 个共享缓冲页。 |
| 单资料首屏切片、取前 200 条 | 0.089 ms | `uq_chunks_material_index` 索引扫描，命中 9 个共享缓冲页。 |

本次所查两条计划没有顺序扫描。关键词仍需在命中的资料切片上做 `to_tsvector` 和子串过滤，后续可用真实分布复验候选规模和尾延时。

在带预置资料的隔离 Compose 环境运行，脚本中的合成数据只在本次事务内使用：

```bash
docker compose exec -T -e PGCLIENTENCODING=UTF8 db psql -X -v ON_ERROR_STOP=1 -U campusclaw -d campusclaw < reports/keyword-plan.sql
```

两项补测在正式录屏之后执行，作为报告附档。
