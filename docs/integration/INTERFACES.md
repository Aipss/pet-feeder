# 边界与字段

统一目标为来源适配 → 单入口 → feeding::Controller → 唯一 Dispense 端口 → A。状态沿 system_state 快照回流。下列映射包含待接部分，P 只运行观测及联网代码，所有真实请求关闭。禁止小程序、计划、视觉、USB 各自直接操作 GPIO。

## B 只读

|目标字段|现有来源和语义|
|---|---|
|pet_present|read_vision().vision.pet_present 搭配 valid，失效输出未知。ROI 多帧状态另取 Result.pet_in_roi，保留三态|
|behavior_state / behavior_valid|拟映射 behavior::Result.rule_a_state / rule_a_valid，随 rule_a_reason，枚举 Unknown、NotEating、Eating。离线 C 映射为 eating，未接实时 OneJSON|
|behavior_timestamp|Result.timestamp，启动内单调毫秒，另保留 captured_ms、sample_ms 与 boot/session/frame，不能直接当 UTC|
|rule_a_state|有效观测下 Present 且净碗重严格小于 5 g 才判 Eating，属于规则输出|
|rule_b_state|辅助重量下降窗口，阈值 2 g，携带 rule_b_reason、drop_g。干扰或无效时保留 Unknown|

VIS03 runtime.hpp 的 Consent 要求碗 rev12、仓 rev7、有效稳定空碗检查等，确认仅本次启动有效，最多 1500000 ms。D02 被动接收无法完成确认，不能为了展示而默认有效。@D1 不包含全部 B3 时序。VIS01.offline.1、VIS02.offline.1 和实时 @B3 不可互换。行为快照永远不产生 feeding_requested。若将来启用自动策略，由 Controller 独立检查到访、重量、可信时间、库存、限额和冷却。

## D 仲裁

* read_weight().hopper / bowl 分别映射 hopper_weight_g / bowl_weight_g。逐路携带 weight_valid、raw_valid、stable、sample_time_ms、calibration_revision、error，拒绝失效、过期和跨启动样本。D01 测试端口要求两路时间差不超过 250 ms，临时补丁另查回退和重复样本。D02 约 400 ms 的报告周期不能替代采样时刻。
* feeding_requested 为建议的事件展示字段，取自显式提交记录，不能从行为、active 或历史结果推断。feeding::Request 含 id、source、target_g、created_ms、source_key。外部 ID 非零，保留高位给自动请求。D01 同批 LocalManual → RemoteManual → Scheduled → AutoVision，忙拒绝。正式 feeding_task.cpp 只有单待处理槽，controller.cpp 优先显式请求，再看自动条件，尚缺同批排序适配。
* D01 与 C 暂用 5–20 整克，底层 dispense_state.hpp 为 5–50 g，集成边界取交集。控制器返回 Submit 和 FeedingState 的 decision_request_id、last_rejection、block、phase、last_outcome、dispense_reason。实际增量取 DispenseState.bowl_delta_g、hopper_delta_g，最终量另取 measured_dispensed_g、error_g，核对 measurement_valid 和 final_measurement_valid。缺终值或停止证据置未知，禁止补发。

## C 请求与回执

* 设备 onenet/protocol.cpp 的属性含视觉、双秤、有效位、时间、故障和喂食摘要。read_environment() 在 UART 路径只取 room。tank、规则与时间戳待扩展物模型和解析，先保留 USB 原始字段。
* C 的 POST /api/feed 仅 SIMULATED。SQLite d01_ids 持久映射字符串到数字 ID，定时计划由 /api/schedules 管理，按计划与触发时刻去重。backend/d01.py 每个请求启动独立模拟场景，不能证明连续账本。HTTP 最长 120 秒，D bridge 要求年龄 <30 秒。不同来源需固定命名空间并持久化，包括重启与日期边界。
* 固件 service/feed_once、cancel_feed 使用消息 id、十进制 request_id、created_utc、target_g 或 target_id。fresh_command 接受 UTC 前 30 秒至后 2 秒，需可信时间。云命令先过 Remote 与日志，再到 feeding::request/cancel。P 关闭 ONENET_REMOTE，LIVE 只读。服务 invoke_reply 表示处理状态，属性 accepted 仅表示云确认。最终 feeding_result 才表达目标、结果、原因及有效增量。模拟 ACCEPTED_SIMULATED 需另看 d01.result，重试先查询原 ID。

## A 唯一动作端口

现有 tools/act04/usb_r2.cpp 的 @B 报 phase、why、fault、hard、used、release 等，授权、超时、截止和停止由台架状态机处理。数字输出低、供电轨已关、机械已闭合是三个独立结论。rev400/profile3 的轨压仍 UNKNOWN。现有台架协议不能直接接到云。

建议复用 feeding/flap_port.hpp 的 IO.begin(hard_end)、pulse、cut、healthy、closed、evidence、permit、record。Shutdown 逐事件检查 complete、digital_low、rail_off、first_high、hard_fault、latched 和独立许可。异常即停止并保持故障，禁止估时替代闭合反馈。当前缺真实 A 实现与授权。P 不注册该端口。后续只读仲裁应使用独立内存端口与账本，禁止写正式额度或伪造硬件确认。
