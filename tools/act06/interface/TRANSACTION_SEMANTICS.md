# 事务关联、幂等与时间

## 调用约定

单线程串行模型。一个 Port 在一次启动内只交给一个 Transactions 或 Adapter。只用底层 initialize、enable_requests 和显式 grant_simulation 操作模拟授权。动作、计时、停止、复位和观察都走同一个事务对象。不要混用底层 submit/tick 与事务入口。没有线程、设备 I/O 或后台自动重试。

业务层使用原 dispense::Actuator::command(command, ticket)。Adapter.context(now, feeding_id) 提供时间与业务号。原 ABI 没有动作 ID，每次 command 调用视作一条新命令，不能用它盲重试。需要动作级重试时调用 Adapter.issue(command, ticket, boot, command_id)，固定首次 context，或重传完全相同的 Transactions::submit(Command)。STOP 使用 stop(boot, target_ticket, now, delivery)。业务动作使用递增 command_id，STOP 走独立票据，command_id=0 专用于 STOP。低层 Request.request_id 对应 command_id，correlation_id 对应 business_request_id。

- boot_id 是非零启动标识。在模拟中由测试提供单调递增值，默认 1 仅用于主机示例。真实随机 boot 需由未来实际传输层独立核对，当前无真实后端。
- business_request_id 可关联多次开、关、部分动作。同一 boot 的 command_id 全局严格递增，和票据分开分配。已受理 ID 重发，比较业务号、动作、时长、来源和原时间，完全相同返回原票据和 replay=true，不执行。参数变化返回 CONFLICT。未受理请求不占用 ID 或票据。受理记录的回放不是再次授权。
- 在软件受理后才分配 uint32_t ticket，零值无效。每个 boot 独立从 1 开始，UINT32_MAX 专留给 STOP，普通动作提前返回 EXHAUSTED。禁止同一启动回绕复用。模拟计数器种子仅用于边界测试。
- 缓存按票据保留最近 32 条受理结果，含 STOP。无时间淘汰。被覆盖的已分配票据返回 EXPIRED，已受理命令号上界保留到复位，低于上界但不存在于缓存的重放也返回 EXPIRED。结果关联键始终是 (boot_id, ticket)。迟到的旧启动或非当前动作事件不能推进新动作。
- events() 输出来源、boot_id、business_request_id、command_id、ticket、target_ticket、event_seq、timestamp_ms、执行与停止状态。event_seq 在本启动内递增。同毫秒按调用顺序串行生效。底层波形事件另有独立序号，按启动与票据关联。主机跟踪向量随测试增长，仅供有界测试，不能当作持久化记录。

## STOP

STOP 不申请普通动作权限，不等待动作队列。指定当前动作票据，空闲且无动作历史时传 0。错误启动返回 STALE_SESSION，错误目标返回 INVALID，避免迟到的停止命令误关联下一动作。原 StopPwm 自动捕获当前目标。相同目标重复 STOP 返回已有票据，直到下一次动作受理。独立 STOP 票据不覆盖原命令结果。首次 STOP 触发中止，复核和故障不会自动解除。

|StopResult|含义|
|---|---|
|STOP_REQUESTED / STOP_IN_PROGRESS|模拟异步停止已请求或正在等待确认|
|STOP_CONFIRMED|模拟数字低态已确认，物理停止未知|
|ALREADY_STOPPED|没有正在执行的命令或该 STOP 已处理，不推断轴或轨压|
|TRANSPORT_ERROR / STOP_UNKNOWN|无法确认送达或停止结果，锁住下一动作|

同一时刻先处理 STOP 则原动作 CANCELLED；先完成则保留 COMPLETED。重复停止不能将故障改成成功。异步 STOP 通过 confirm_stop 或 advance 推进。断联或 STOP 超时保留 STOP_UNKNOWN 与 recovery_required。已请求的 STOP 即使无传输，也保留独立本地票据用于追溯。

## 查询和超时

query(boot,ticket,waited_ms=0) 与 snapshot() 都是立即返回的内存查询。FOUND 为终态，PENDING 为排队或运行，NOT_FOUND 为零值或未分配，EXPIRED 为缓存淘汰，STALE_SESSION 为旧启动。TRANSPORT_ERROR 可附最后已知的本地结果，不能作为新回执。QUERY_TIMEOUT 以调用方观测到的等待值注入，不睡眠、不重发。只有显式 advance 推进模拟时钟，调用方必须持续服务。

|时间|行为|
|---|---|
|ACK 250 ms|沿用 D 的 dispense/controller.cpp。acknowledge 记录收到 ACK；丢失时 ack_timeout 与执行终态独立，晚到 ACK 不擦除超时记录|
|执行 185 ms|模拟服务超时 Cause::ExecutionTimeout，独立于 ACK、查询和 STOP。真实 ACT04 软件截止未修改|
|STOP 100 ms|本模拟夹具的等待边界，Cause::StopTimeout，停止未知，禁止下一动作|
|查询 50 ms|本模拟夹具的查询预算，超时不改变执行状态|
|旧 boot|立即隔离，与超时无关|

后两项仅为主机故障注入参数。模拟不是硬实时控制，也不会替代真实独立截止。
