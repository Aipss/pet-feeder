# Task D 主机接口 · C++17

仅主机模拟。没有 GPIO、串口、ESP32、真实许可、签名或供电依赖。默认 Port 为 REAL_LOCKED。REAL_AUTHORIZED 仅预留，当前构造此模式仍锁定。MockActuator 显式 SIMULATION，所有事件都是软件模型结果。

## ADDENDUM-02

事务入口见 [事务语义](TRANSACTION_SEMANTICS.md)、[结果映射](RESULT_MAPPING.md) 和[复位恢复](RESET_RECOVERY.md)。以下 Port 用法仅限独立底层测试，业务集成使用 Transactions 或 Adapter，二者不混用。

## 运行

解压到任意新目录。独立示例及测试只需 C++17 编译器。

    g++ -std=c++17 -Wall -Wextra -Werror example.cpp -o example
    ./example
    g++ -std=c++17 -Wall -Wextra -Werror test_actuator.cpp -o test_actuator
    ./test_actuator
    g++ -std=c++17 -Wall -Wextra -Werror test_transactions.cpp -o test_transactions
    ./test_transactions

Linux 有 GNU timeout 时可用 bash run.sh 一次完成。将 Task D 仓库绝对路径作为唯一参数还会编译原始 feeding/controller.cpp 与 dispense/controller.cpp，执行 test_controllers.cpp。只在临时目录写入二进制。使用 Windows 可将上述输出名加 .exe。

## 接口

单线程串行调用，毫秒单调时间。Port.initialize() 到 Disabled，enable_requests() 到 AwaitPermit。仅 MockActuator 接受 grant_simulation(递增会话号, 是否位置夹具) 进入 Ready。submit(Request) 接收递增 request_id、action、duration_ms、source、requested_at_ms、session_id、correlation_id。相关 ID 沿用上层 feeding_id。tick(session,id,now,link) 驱动模拟时钟，不匹配的 ID 对当前动作无效。没有后台线程，不提供物理看门狗。

NEUTRAL_CANDIDATE 是 1500 µs 候选，未验证静止。FORWARD、REVERSE 仅逻辑方向，不推断开闭、顺逆或出粮。动作固定 100 ms，不接受业务 PWM。QUERY 通过 state() 读取。STOP 绕开权限和普通动作，空闲无副作用，待用模拟许可会撤销，执行中立即结束，重复幂等，故障中保留锁存。受理 STOP 不证明物理断电。

事件由 events() 按会话、请求及相关 ID 输出。Accepted、EnableRequested、PwmStart、PwmEnd、DisableRequested、DigitalLow、Finished 分别记录受理、请求动力、波形窗口起止、撤销动力、数字低态、终止。Stop、Timeout、Fault 标出异常路径。模型按 60 ms 等待及 100 ms 窗口推进，185 ms 服务超时或断联锁存。PhysicalStart/PhysicalEnd 仅由 record_observation 在终止后依据同一会话、请求和独立证据编号记录。不会据此确认位置、解除复核或修改数字事件。无独立观察时 actual_rail_voltage、physical_start_ms、physical_end_ms 均无值，rail_observable 和 physical_power_off_confirmed 为 false。digital_low_confirmed 不改变这些字段。

执行一次即消耗许可，完成进入 Review，禁止下一次动作。故障进入 Fault，不提供清锁接口。调用方读取 fault、hard_fault、fault_reason、review_required、permit_valid、action_used、calibrated、can_accept_next_action、next_action_block_reason。仅模拟夹具可以显式赋予另一会话，不能复用旧请求。

## dispense::Actuator 适配

使用 actuator_adapter.hpp，传入 Port 引用，并在每轮 command 前通过 context 传入当前时间和 feeding_id。普通动作票据从 1 开始，仅 Ok 分配。STOP 另分配关联票据，传输异常时保留追溯记录。command_interruption() 在停止后返回 ExternalStop，锁存故障返回 ServoFault。StopPwm 不经普通队列。Arm、Disarm、ClearFault 不在此接口授权范围。独立的 D01 feeding::flap::IO 要求原始脉宽和物理位置证据，本包未将其绑定真实舵机。

|detail|servo::Result|
|---|---|
|ACCEPTED|Ok，仅受理|
|BUSY / INVALID / DISABLED|Busy / Invalid / Disabled|
|FAULT_LATCHED / TIMEOUT|Hardware|
|REJECTED / NOT_AUTHORIZED / CALIBRATION_REQUIRED / REVIEW_REQUIRED / CONFLICT / EXPIRED / STALE_SESSION / EXHAUSTED|Rejected|

MoveClosed、MovePartial、MoveOpen 在真实后端均返回 CALIBRATION_REQUIRED。仅显式位置夹具使用独立 FixtureClosed、FixturePartial、FixtureOpen，不转换成旋转方向。联调通过测试桥接 feeding::Dispense 与 dispense::Controller，使用内存账本、合成双秤与合成闸门。估计完成 motion_estimated_complete 和 physical_position_verified 始终分开。真实固件、任务及 ABI 未改。

本机联调基线为 Task D 2282a88，GCC 12.4，结果见 RESULTS.txt。模拟台账和估计位置不能用作实板验收。


包含 D 线源码时的手工联调命令（从解压目录执行，D_ROOT 为 D 仓库绝对路径）：

    c="$D_ROOT/firmware/petfeeder/components"
    g++ -std=c++17 -Wall -Wextra -Werror -pedantic -I"$c" -I"$c/system_state" -I"$c/vision_core" test_controllers.cpp "$c/dispense/controller.cpp" "$c/feeding/controller.cpp" -o test_controllers
    ./test_controllers
