# C04 HTTP v1

默认 http://127.0.0.1:8765，JSON UTF-8，写请求需 X-Pet: 1，正文至多 4096 字节。仅适用于可信本机，该标记无鉴权能力。成功 200，参数错误 400，缺标记 403，资源不存在 404，内部错误 500，数据源失败 502。错误对象含 source 和 error。业务拒绝为 HTTP 200 加 status。读取 LIVE 失败不会切换模式。

|方法与路径|输入与结果|
|---|---|
|GET /health|代理 ok、source、session_id、simulation_only|
|GET /api/status|见 FIELD_MAPPING.md，schema_version=1，valid 按字段表示可解析性，另看 stale。时间 ISO 8601 +08:00，回放 timestamp=null，boot_ms、frame、accepted、submitted 为历史值|
|GET /api/history|上海自然日最近七天 days、模拟 events、photos 空列表、仅回放附 telemetry 脱敏样本。无真实历史查询|
|GET /api/events|最多 50 条最新请求，倒序|
|GET /api/requests/{id}|单条审计|
|GET /api/schedules|按时间返回每日计划数组，含 id、next、last，禁用时 next=null|
|POST /api/schedules|完整对象如 `{"time":"08:00","target_g":20,"enabled":false}`，返回 id|
|PUT /api/schedules/{id}|同 POST，全量更新，返回 id|
|DELETE /api/schedules/{id}|无正文，返回 id，保留审计|
|POST /api/feed|request_id 为 1–80 位英数、下划线或短横线，保留 timer- 前缀。mode 必须为 SIMULATED、target_g 为 5–20 整克、expires_at 为带时区 ISO 时间，未来不超过 120 秒|

手动与定时共用 Store.feed 和 Simulator.decide，后者为 D 线适配边界。真实模式一律拒绝，--fault 表示模拟故障锁，LIVE 只读故障状态与沙盒独立。REQUESTED 是客户端发送中。代理以 SQLite 事务记录 ACCEPTED_SIMULATED、REJECTED、EXPIRED 或 FAILED、reason、request_id、source（MANUAL/SCHEDULE）、mode、target_g、created_at、expires_at、session_id、schedule_id、scheduled_at、delay_s。相同 ID 返回首次记录，即使参数变化。超时先查询原 ID。格式不完整的 HTTP 请求不进入审计。

Asia/Shanghai 使用现代固定 UTC+8。每 0.5 秒扫描当日计划，按 ID、日期、HH:mm 唯一，窗口 [0,window) 秒，过期跳过，编辑启用前的时刻不追补。next 为下一未来计划时刻。代理停止期间不保证触发。真实消耗需要经核实的称重、补粮和人工转移记录，图表只统计模拟受理目标。

LIVE 固定 GET https://iot-api.heclouds.com/thingmodel/query-device-property，product_id、device_name 为查询参数，Authorization 仅在代理使用。code=0 且含可用数据时才返回监测结果。reported_at、field_stale、reported_flags 分别给出每项上报时间、是否过期与有效位。有效位和对应值要求同毫秒，不同通道可异时。timestamp 为最新识别属性上报时间，有称重标志时 stale 只汇总已返回的称重标志，任一超过 30 秒为 true。其余情况按全部识别项汇总。未配对、冲突、无效的重量为 null。已配对但过期的历史重量仅供审计，valid=false，前端隐藏。W2 每路采样时间由设备明确写入 OneJSON 的值和标志，不允许时间窗口猜配。connection 保持 UNKNOWN；10421 报错时返回 502、OFFLINE 和 error_code。详见 ONENET_LIVE_TEST.md。

可选 --d01-weights 与 --d01-host 路径及新增 data_source、weights、d01 字段见 D01_INTEGRATION.md。启用主机时请求超过 20 g 被拒绝。默认 API 路由与 C01 相同。

### C03-L 课程限制

/health 与 /api/status 的 capabilities 提供 min_target_g=5、max_target_g=20、default_target_g=20、step_g=1。/health 的 d01_host 表示是否配置主机模拟。所有模式只接受 5–20 的 JSON 整数。超范围手动请求返回 REJECTED，计划新增或修改返回 HTTP 400。历史回执按 request_id 保持幂等。旧计划越界时保留数据库原值，列表返回 stored_enabled 原始开关、enabled=false、next=null、blocked_reason 说明。须显式修正并启用才可调度。

C04 的 backend.check --prompt --serve 使用回环 8767。LIVE 的 connection 与时效分别显示，HTTP 502 的 error_code 供界面分类。无实际进食分类时 eating=UNKNOWN。可选 --vis02-events 只接收 VIS02.offline.1 的 SYNTHETIC_SCENARIO 文件，单独回放，互斥 D01 与 LIVE，不合并历史或实际样本。规则 A 只透传有效状态，规则 B 只显示观察候选，不驱动喂食。
