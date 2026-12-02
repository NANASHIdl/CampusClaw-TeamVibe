## ADDED Requirements

### Requirement: Bearer 令牌与 Cookie 双凭据

系统 SHALL 默认仅通过 HttpOnly Cookie 发放浏览器会话凭据。无浏览器请求标记的命令行客户端可用 `X-Auth-Mode: bearer` 显式请求 Cookie 与 HS256 Bearer 令牌（`SESSION_SECRET` 签名，
payload 仅 `sub`/`jti`/`iat`/`exp`，TTL `SESSION_TTL_SECONDS` 默认 86400 秒）；
`get_current_user` 先读 Cookie、无 Cookie 再读 `Authorization: Bearer`；
Cookie 服务端时效独立为 720 分钟。角色与班级只从服务端会话行/成员行读取，`jti` 即会话行编号，注销删行即双吊销。

#### Scenario: ID-20 登录双凭据成功

- **前置条件**：种子学生属于 A 班。
- **操作**：命令行客户端以正确口令及 `X-Auth-Mode: bearer` 提交 `POST /api/v1/auth/login`。随后以浏览器默认方式登录。
- **可观测结果**：HTTP 200；`code=0`；`data.access_token` 为三段式 JWT；响应同时 `Set-Cookie`（HttpOnly）；用该 Bearer 调 `GET /api/v1/me` 返回 200 且 `class_id` 为 A 班。浏览器请求仅收到会话 Cookie，响应体没有令牌。

#### Scenario: ID-21 令牌格式或签名非法

- **前置条件**：持有签名错误、算法非 HS256、或缺 `sub`/`jti`/`exp` 的令牌。
- **操作**：以 `Authorization: Bearer <令牌>` 调 `GET /api/v1/me`。
- **可观测结果**：三种构造均 HTTP 401；`code=1101`；`data=null`；响应体与无凭据请求除 `request_id` 外逐字节相同。

#### Scenario: ID-22 令牌过期不可用

- **前置条件**：签发 `exp` 已过的令牌（测试把 TTL 配成 1 秒后等待）。
- **操作**：持过期令牌调 `GET /api/v1/me`。
- **可观测结果**：HTTP 401；`code=1101`；令牌不可用，不返回任何用户数据。

#### Scenario: ID-23 注销后 jti 吊销

- **前置条件**：登录取得 Bearer 与 Cookie。
- **操作**：`POST /api/v1/auth/logout` 后，分别用旧 Bearer 与旧 Cookie 调 `GET /api/v1/me`。
- **可观测结果**：两次均 HTTP 401 `code=1101`；会话行不存在，两种凭据同时失效。

#### Scenario: ID-24 请求侧班级与角色声明被丢弃

- **前置条件**：A 班学生持有效 Bearer。
- **操作**：`GET /api/v1/sessions?class_id=<B班>` 并附 `X-Role: teacher` 头。
- **可观测结果**：HTTP 200；返回数据仍属 A 班会话；该参数与头被忽略；教师接口仍按学生角色拒绝。

#### Scenario: ID-25 数据库不可达

- **前置条件**：数据库连接被切断（测试替身使会话查询抛 DBAPIError）。
- **操作**：持有效 Bearer 调 `GET /api/v1/me`。
- **可观测结果**：HTTP 503；`code=1503`；`message` 为「服务暂时不可用，请稍后再试」；不说成口令错误。

#### Scenario: ID-26 无任何凭据

- **前置条件**：未登录。
- **操作**：不带 Cookie 也不带 Authorization 调 `GET /api/v1/sessions`。
- **可观测结果**：HTTP 401；`code=1101`；不清空任何数据。