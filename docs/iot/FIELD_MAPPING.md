# 字段和缺口

以 docs/onenet_thing_model.json 与 firmware/petfeeder/components/onenet/protocol.cpp 为准。根目录 thingmodel-json-import.json 为 func_* 控制台模板。原模型校验 2/2 见 evidence/model.txt。下表“同名”即内部键就是已有 identifier。LIVE 只展示每个通道分别按同毫秒有效位匹配的监测子集，旧值不会用作当前有效样本。REPLAY 默认播放 S14R，可独立选择 D01 重量历史。

|内部字段|已有 identifier|类型 / 单位|来源及实际可用性|缺失处理和后续固件配合|
|---|---|---|---|---|
|pet_present|pet_present + vision_valid|bool|视觉，回放由 vision_task.cpp 的 valid 和 vision_core/vision_state.hpp 枚举 1 未在场、2 在场转换|无效 null，现有属性可用|
|hopper_weight_g|hopper_weight_g + hopper_weight_valid|double g|HX711，S14R 未开|无效 null，D 校准并上报|
|bowl_weight_g|bowl_weight_g + bowl_weight_valid|double g|同上|同上，允许有效负数|
|temperature_c|temperature_c + environment_valid|double °C|环境传感器，本场无|无效 null，需启用采集|
|humidity_rh|humidity_rh + environment_valid|double %RH|同上|无效 null，需启用采集|
|fault_active|同名|bool|固件快照，LIVE 可映射|缺失 null，不能据此解锁|
|fault_reason|同名|int32 代码|设备侧，当前代理未消费|未知，待联调解释|
|auto_feeding_enabled、feeding_active|同名|bool|控制器，安全版关闭|不展示，待集成|
|feeding_state、daily_feeding_count、cooldown_remaining_s|同名|int32 状态、次、秒|控制器，模型已定义|不展示，需实际执行结果|
|daily_feeding_g|同名|double g|日喂食量，非实际食用量|不推断消耗，待验证|
|time_valid、wifi_rssi|同名|bool、int32 dBm|时间及网络，原始属性值未留存|不推断在线，无需新增标识|
|last_feed_at、last_actual_g|无直接属性|ISO 时间、double g|feeding_result 事件含 measurement_valid、bowl_delta_g、hopper_delta_g|均 null，需 D 确认结果口径并接事件时间|
|eating、photo|无|枚举、URL|无行为或授权图片|UNKNOWN、null，需 B 视觉事件|
|connection、timestamp|无直接属性|枚举、ISO 时间|属性时间不证明连接，日志只有启动毫秒|UNKNOWN、null，需 A 心跳和统一时钟|
|source、schema_version、session_id、valid、units、stale|无|字符串、整数、字符串、对象、对象、bool|代理元数据|非设备物模型，无需新增|
|actuator_available、manual_allowed|无|bool|本地固定 false|不开放真实操作|
|request_id、target_g|feed_once 输入同名|字符串、double g|本地仅模拟，5–20 整克|未来需 D 映射持久递增数字 ID、created_utc 及最终回执，本地 ID 禁止直接下发|

C02-L 新增的 reported_at、reported_flags、field_stale、data_source、weights、d01 均属代理扩展，不是物模型标识。D01 H/B 分别映射 hopper_weight_g、bowl_weight_g；稳定性与标定状态独立保留。D01 模拟结果绝不写入 last_actual_g。见 D01_INTEGRATION.md。

C04 可选输入 VIS02.offline.1。pet_present 依赖 vision_valid，behavior_source=VIS02_RULE_A 的 rule_a_state 在 behavior_valid 与 rule_a_valid 时映射本地 eating。rule_b_state 依赖 rule_b_valid，仅作辅助候选。均无现有 OneNET identifier，无人工行为标签。VIS03 的原始 @B3 帧须由 B 线解码，当前代理不读串口。
