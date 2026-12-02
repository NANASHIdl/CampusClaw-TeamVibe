# 数据字典 · CampusClaw · TeamVibe

本文件是字段含义的**唯一处**。结构变更必须同步本文件（`make check` 的 `docs-lint` 会校验 `backend/app/models/` 中的表名与字段名在此都有条目）。
字段命名、审计字段、迁移纪律见 `docs/specs/07-数据规范.md`。

约定：

- 主键统一 `id CHAR(26)`（ULID），不展示给用户，只用于接口与日志。
- 时间统一 `TIMESTAMPTZ`，UTC 存储；后缀 `_at`。
- `敏感级` 取值：公开 / 内部 / 敏感 / 机密（定义见 `docs/specs/07-数据规范.md` §5）。
- 所有业务表带 `created_at`、`updated_at`、`created_by`（下文不再重复列出，除非有额外约束）。

---

## users — 用户

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 用户标识 | 内部 |
| `email` | VARCHAR(160) | UNIQUE, NOT NULL | 登录名，校内邮箱 | 敏感 |
| `display_name` | VARCHAR(60) | NOT NULL | 显示名 | 内部 |
| `password_hash` | VARCHAR(72) | NOT NULL | bcrypt(cost=12) 结果 | 机密 |
| `is_active` | BOOLEAN | NOT NULL DEFAULT true | 是否可登录 | 内部 |

## classes — 班级

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 班级标识，即 `class_id` | 内部 |
| `name` | VARCHAR(40) | NOT NULL | 班名，如「2026 秋 · 数据结构 · 3 班」 | 内部 |
| `join_code` | CHAR(8) | UNIQUE, NOT NULL | 学生入班码，大写字母+数字 | 敏感 |
| `owner_id` | CHAR(26) | FK users.id, NOT NULL | 建班教师 | 内部 |
| `archived_at` | TIMESTAMPTZ | NULL | 结课归档时间 | 内部 |

## memberships — 班级成员

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 成员关系标识 | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NOT NULL | 所属班级 | 内部 |
| `user_id` | CHAR(26) | FK users.id, NOT NULL | 成员 | 内部 |
| `role` | VARCHAR(10) | CHECK IN ('teacher','student') | 班内角色 | 内部 |

唯一索引：`UNIQUE(class_id, user_id)` —— 重复入班靠它保证幂等，不靠应用层「先查再插」。

## auth_sessions — 登录会话

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 会话记录标识（不是令牌） | 内部 |
| `user_id` | CHAR(26) | FK users.id, NOT NULL | 会话所属用户 | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NULL | 登录时选定的班级；**`class_id` 的唯一来源** | 内部 |
| `token_hash` | VARCHAR(64) | UNIQUE, NOT NULL | 令牌的 SHA-256，**不存原值** | 机密 |
| `expires_at` | TIMESTAMPTZ | NOT NULL | 过期时间，默认登录后 720 分钟 | 内部 |
| `ip` | VARCHAR(45) | NOT NULL DEFAULT '' | 登录来源 IP，仅用于失败计数与审计 | 敏感 |

注销即删除本行；过期由启动清理任务回收。

## login_attempts — 登录失败计数

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 计数记录标识 | 内部 |
| `email` | VARCHAR(160) | NOT NULL | 尝试登录的邮箱（不校验是否存在，避免枚举） | 敏感 |
| `ip` | VARCHAR(45) | NOT NULL DEFAULT '' | 来源 IP | 敏感 |
| `fail_count` | INTEGER | NOT NULL DEFAULT 0 | 连续失败次数，成功即清零 | 内部 |
| `locked_until` | TIMESTAMPTZ | NULL | 锁定到期时间；连续失败 5 次后置为 15 分钟后 | 内部 |

唯一索引：`UNIQUE(email, ip)`。

## materials — 资料

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 资料标识，即 `material_id` | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NOT NULL | 所属班级（授权判定依据） | 内部 |
| `title` | VARCHAR(120) | NOT NULL | 展示标题，默认取原始文件名去扩展名 | 内部 |
| `original_filename` | VARCHAR(200) | NOT NULL | 上传时的原始文件名，仅展示 | 敏感 |
| `stored_filename` | VARCHAR(80) | NOT NULL | 服务端重命名：`<material_id>.<ext>` | 内部 |
| `mime` | VARCHAR(80) | NOT NULL | 校验后的 MIME | 内部 |
| `size_bytes` | BIGINT | CHECK > 0 AND <= 20971520 | 文件大小，上限 20 MiB | 内部 |
| `status` | VARCHAR(12) | CHECK IN ('pending','processing','ready','failed') | 处理状态，见产品规范 §6 | 内部 |
| `failure_reason` | VARCHAR(200) | NULL | `status=failed` 时的原因 | 内部 |
| `chunk_count` | INTEGER | NOT NULL DEFAULT 0 | 切片数 | 内部 |
| `uploaded_by` | CHAR(26) | FK users.id, NOT NULL | 上传者 | 内部 |
| `deleted_at` | TIMESTAMPTZ | NULL | 软删时间，7 天后硬删 | 内部 |

索引：`(class_id, created_at DESC, id DESC)`（列表分页与唯一兜底键）、`(class_id, status)`。

## chunks — 切片

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 切片标识 | 内部 |
| `material_id` | CHAR(26) | FK materials.id, NOT NULL | 所属资料 | 内部 |
| `class_id` | CHAR(26) | NOT NULL | 冗余班级标识，检索时用于强制过滤 | 内部 |
| `chunk_index` | INTEGER | CHECK >= 0 | 资料内序号，从 0 起 | 内部 |
| `content` | TEXT | NOT NULL | 切片正文（800 字符，重叠 120） | 敏感 |
| `char_count` | INTEGER | NOT NULL | 字符数 | 内部 |
| `char_start` | INTEGER | NOT NULL | 切片在正文中的起始字符下标（含） | 内部 |
| `char_end` | INTEGER | NOT NULL | 切片在正文中的结束字符下标（不含） | 内部 |
| `vector_id` | VARCHAR(64) | NULL | 向量库点 ID：`chunks.id` 的 UUID 写法 | 内部 |

唯一索引：`UNIQUE(material_id, chunk_index)`；索引 `(class_id)`。

## sessions — 提问会话

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 会话标识，即 `session_id` | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NOT NULL | 所属班级 | 内部 |
| `user_id` | CHAR(26) | FK users.id, NOT NULL | 发起人；历史会话只本人可见 | 敏感 |
| `agent_id` | CHAR(26) | FK tutor_agents.id, NOT NULL | 建会话时选定的智能体，此后不变 | 内部 |
| `title` | VARCHAR(30) | NOT NULL DEFAULT '新会话' | 首轮提问取前 24 字覆盖占位串 | 敏感 |
| `closed_at` | TIMESTAMPTZ | NULL | 关闭时间，关闭后不可再提问 | 内部 |

索引：`(user_id, updated_at)`（列表按 updated_at 倒序）、`(class_id)`。

## messages — 消息

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 消息标识（ULID 时序即说话顺序） | 内部 |
| `session_id` | CHAR(26) | FK sessions.id CASCADE, NOT NULL | 所属会话 | 内部 |
| `role` | VARCHAR(10) | CHECK IN ('user','assistant') | 说话方 | 内部 |
| `content` | TEXT | NOT NULL | 正文；助手正文带 `[n]` 编号 | 敏感 |
| `citations_json` | TEXT | NULL | 出处数组 JSON，结构见下；仅助手消息 | 敏感 |
| `skill_name` | VARCHAR(32) | NULL | 本次命中的技能名；仅助手消息 | 内部 |
| `prompt_version` | INTEGER | NULL | 生成该回答的提示词版本 | 内部 |
| `truncated` | BOOLEAN | NOT NULL DEFAULT false | 流式中途失败时以已生成部分落库 | 内部 |

`citations_json` 元素结构（由服务端按命中结果生成，不采信模型输出）：

```json
{ "n": 1, "material_id": "01HQ...", "chunk_index": 3, "title": "第三章 复杂度", "snippet": "……" }
```

只增不改：对消息的「修改」一律新增行。索引：`(session_id, id)`。

## ask_logs — 提问日志

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 日志标识 | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NOT NULL | 所属班级 | 内部 |
| `user_id` | CHAR(26) | FK users.id, NOT NULL | 提问人 | 敏感 |
| `session_id` | CHAR(26) | FK sessions.id, NOT NULL | 关联会话 | 内部 |
| `question_len` | INTEGER | NOT NULL | 提问字符数（**不存原文**） | 内部 |
| `hits` | INTEGER | NOT NULL | 命中切片数 | 内部 |
| `latency_ms` | INTEGER | NOT NULL | 端到端耗时 | 内部 |
| `prompt_version` | INTEGER | NULL | 本次使用的提示词版本 | 内部 |
| `outcome` | VARCHAR(10) | CHECK IN ('ok','no_hit','failed') | 结果分类 | 内部 |

只增不改。教师端读这张表，**不读 `messages`**，避免把学生提问原文暴露给非本人。

## tutor_agents — 智能体

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 智能体标识 | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NOT NULL | 所属班级；跨班不可见 | 内部 |
| `name` | VARCHAR(64) | NOT NULL, UNIQUE(class_id,name) | 名称，班内唯一 | 内部 |
| `prompt` | TEXT | NOT NULL DEFAULT '' | 角色提示词 ≤2000 字；空=回退默认角色 | 内部 |
| `enabled` | BOOLEAN | NOT NULL DEFAULT true | 停用后学生列不到选不了；已有会话不受影响 | 内部 |

## skills — 技能

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 技能标识 | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NOT NULL | 所属班级 | 内部 |
| `name` | VARCHAR(32) | NOT NULL, UNIQUE(class_id,name) | 名称；含「解题引导」触发不给最终答案 | 内部 |
| `trigger_text` | VARCHAR(120) | NOT NULL | 适用条件，按逗号/顿号/分号/竖线切词计分 | 内部 |
| `description` | TEXT | NOT NULL | 空行以下正文 ≤2000 字，整段进系统消息 | 内部 |
| `tools_json` | TEXT | NOT NULL DEFAULT '[]' | 工具列表 JSON：knowledge_search 或 工具名@服务器名 | 内部 |
| `source_text` | TEXT | NOT NULL | 教师提交的整份文件 ≤8000 字，可取回再编辑 | 内部 |
| `subject_text` | VARCHAR(32) | NOT NULL DEFAULT '' | 资料范围；非空时检索结果按标题含该词再过滤 | 内部 |
| `enabled` | BOOLEAN | NOT NULL DEFAULT true | 停用即不参与路由 | 内部 |
| `seed_key` | VARCHAR(64) | NULL, UNIQUE | 预置技能幂等键；教师自建为 NULL | 内部 |

## tutor_agent_skills — 智能体×技能绑定

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `agent_id` | CHAR(26) | PK, FK tutor_agents.id CASCADE | 智能体 | 内部 |
| `skill_id` | CHAR(26) | PK, FK skills.id CASCADE | 技能；只能绑本班 | 内部 |

## tutor_agent_materials — 智能体×材料绑定

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `agent_id` | CHAR(26) | PK, FK tutor_agents.id CASCADE | 智能体 | 内部 |
| `material_id` | CHAR(26) | PK, FK materials.id CASCADE | 材料；只能绑本班；空绑定合法 | 内部 |

绑定是关系不是快照：教师改绑定，下一次提问即按新关系作答。

## mcp_servers — MCP 服务器登记

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 服务器标识 | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NOT NULL | 所属班级 | 内部 |
| `name` | VARCHAR(64) | NOT NULL, UNIQUE(class_id,name) | 服务器名（引用 @ 右侧），班内唯一 | 内部 |
| `base_url` | VARCHAR(200) | NOT NULL | 如 http://mcp-demo:8090 | 内部 |
| `credential_ref` | VARCHAR(100) | NOT NULL DEFAULT '' | 部署环境 `MCP_CREDENTIALS_JSON` 中的凭据标识；数据库不存令牌原值 | 内部 |
| `connected` | BOOLEAN | NOT NULL DEFAULT false | 最近一次连接是否成功 | 内部 |
| `last_error` | VARCHAR(200) | NULL | 连接失败的可读原因 | 内部 |

## mcp_tools — 工具清单缓存

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 清单项标识 | 内部 |
| `server_id` | CHAR(26) | FK mcp_servers.id CASCADE, NOT NULL | 所属服务器 | 内部 |
| `name` | VARCHAR(64) | NOT NULL, UNIQUE(server_id,name) | 工具名 | 内部 |
| `description` | TEXT | NOT NULL DEFAULT '' | 发现结果原样，进提示词供模型判断 | 内部 |
| `input_schema_json` | TEXT | NOT NULL DEFAULT '{}' | JSON Schema；模型填参、宿主校验共用 | 内部 |

清单＝最近一次成功发现结果：连接整体替换，断开清空。

## mcp_tool_calls — 工具调用记录

| 字段 | 类型 | 约束 | 含义 | 敏感级 |
| --- | --- | --- | --- | --- |
| `id` | CHAR(26) | PK | 记录标识 | 内部 |
| `class_id` | CHAR(26) | FK classes.id, NOT NULL | 所属班级；查询只返回本班 | 内部 |
| `server_name` | VARCHAR(64) | NOT NULL | 服务器名快照（删除后仍可展示） | 内部 |
| `tool_name` | VARCHAR(64) | NOT NULL | 工具名 | 内部 |
| `tool_ref` | VARCHAR(140) | NOT NULL | 工具名@服务器名 | 内部 |
| `status` | VARCHAR(10) | CHECK IN ('ok','rejected','error') | 成功/被拒/出错 | 内部 |
| `detail` | TEXT | NOT NULL DEFAULT '' | 成功=返回节选；失败=原因 | 内部 |
| `user_id` | CHAR(26) | FK users.id, NOT NULL | 触发人 | 敏感 |
| `session_id` | CHAR(26) | FK sessions.id, NOT NULL | 所在会话 | 内部 |
| `round` | INTEGER | NOT NULL DEFAULT 1 | 本次提问的第几轮调用 | 内部 |

只增不改；无修改/删除接口。服务器已不存在时的调用无处归属，不写记录。
索引：`(class_id, created_at)`。

---

## quiz_attempts — 讲义自测

仅本人在当前班级下读写。资料软删后关联练习不可见，资料、班级或用户硬删时级联删除。数据无向量、缓存和附件副本，备份随既有周期轮转。

| 字段 | 类型 | 约束与含义 | 分级 |
| --- | --- | --- | --- |
| `id` | `CHAR(26)` | PK，ULID | 内部 |
| `class_id` | `VARCHAR(26)` | 非空，FK `classes.id` | 内部 |
| `material_id` | `VARCHAR(26)` | 非空，FK `materials.id`，索引 | 内部 |
| `created_by` | `VARCHAR(26)` | 非空，FK `users.id`，作答人 | 敏感 |
| `questions` | `JSON` | 非空，有序题目、答案及出处快照 | 敏感 |
| `result` | `JSON` | NULL 表示未提交，否则为首次提交的有序作答与成绩快照 | 敏感 |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | 非空，UTC 创建与更新时间 | 内部 |

## 派生存储（非关系库）

| 存储 | 内容 | 一致性 |
| --- | --- | --- |
| Qdrant `campusclaw_chunks` | 点 ID = `chunks.id`，payload `{class_id, material_id, chunk_index}` | 以 `chunks` 表为准，可整表重建 |
| `uploads/<class_id>/<material_id>.<ext>` | 原始附件 | 以 `materials` 行为准；删除按副本清单执行 |
