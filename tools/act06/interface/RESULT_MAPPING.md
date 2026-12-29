# 接口结果映射

保留原公共 ABI。Adapter.detail 表示最近一次提交详细原因。ticket 只表明存在可查询的本地记录。普通拒绝不分配票据。StopPwm 在传输失败时也可留有本地 STOP 票据，此时返回 Hardware，必须检查 stop_reply。

|提交或调用结果|servo::Result|
|---|---|
|ACCEPTED|Ok，仅软件受理|
|BUSY / INVALID / DISABLED|Busy / Invalid / Disabled|
|NOT_AUTHORIZED、CALIBRATION_REQUIRED、REVIEW_REQUIRED、REJECTED|Rejected|
|CONFLICT、STALE_SESSION、EXPIRED、EXHAUSTED|Rejected，禁止重发为新动作|
|FAULT_LATCHED、TIMEOUT|Hardware，详细原因见查询记录|

|独立维度|结果及映射|
|---|---|
|执行|QUEUED、RUNNING、COMPLETED、FAILED、CANCELLED、INTERRUPTED。动作受理即开始模拟，异步 STOP 使用 QUEUED。失败原因由 cause 保存，不改写原提交结果|
|停止|NOT_REQUESTED、STOP_PENDING、DIGITAL_STOP_CONFIRMED、PHYSICAL_STOP_CONFIRMED、STOP_UNKNOWN。PHYSICAL_STOP_CONFIRMED 仅预留。停止未知独立可见，不能折叠为 FAILED|
|证据|physical_motion_observed 为空表示未知，时间同样可空。physical_position_verified、physical_power_off_confirmed 为 false 表示未经确认，rail_observable 与 rail_voltage_valid 均为 false，actual_rail_voltage 无值|
|旧接口投影|project_ack(boot,ticket,gate) 仅投影有 ACK 的指定结果到 last_ticket、last_result 和 command_time_ms。投影错误会话或未确认票据返回 false。STOP 投影后仍可查询或重投影原动作。调用者按当前等待的票据选取，不能按 latest 推断原动作|
|位置和时间|模拟夹具按软件执行结果单独更新 commanded_position、motion_estimated_complete。physical_position_verified 不随这些字段变化。PWM 起止不生成轴起止时间|

来源由后端写入每条事务变化、结果及低层事件。默认 REAL_LOCKED。即使传入 REAL_AUTHORIZED 构造仍锁定。只有 SIMULATION 可授予测试会话。observe_simulation 只收匹配模拟来源、启动、票据、会话、命令及证据号的终态观察。模拟包不提供真实证据写入器、签名器或硬件实现；严禁转录为实测。操作层面对没有传输后端的 STOP 返回 TRANSPORT_ERROR，绝不声称物理断电。
