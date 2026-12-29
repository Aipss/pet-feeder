# INT01-B · Presence 三态核查

2026-12-30。固件 7946462628250883f25ce642083385d66a87f3c8，C 线离线对照 d7bbec5e0958ed9a1be92bbd0f1dae58b73e1569。W1 的 pairs.csv 实读 1866 行，全部 vv=1、presence=1、roi=0，即均为 ABSENT。该分布不能证明真实正例的检测能力。

|生产状态|@D1 vv / presence|@V4 vision_valid / pet_present|OneJSON vision_valid / pet_present|
|---|---|---|---|
|UNKNOWN|0 / 0|0 / 0 占位，解析为 null|false / 省略|
|ABSENT|1 / 1|1 / 0|true / false|
|PRESENT|1 / 2|1 / 1|true / true|

- **PRESENCE_ENUM_AUDIT PASS**。vision_core/vision_state.cpp 从同一多帧确认布尔量分别写入枚举和 pet_present。没有把原始枚举按非零转为在场。有效 ROI 命中与确认在场有时间差。冻结规则为 5 帧窗口至少 3 次命中，连续 5 次阴性退出。OLED 和 feeding 对枚举显式比较。CORE 不启动视觉，保持 UNKNOWN，不发 @V4。
- **PRESENCE_CLOUD_MAPPING PASS**。system_state::read_vision 在锁内 tick。cloud_task.cpp 的 read 取该快照，枚举位移仅供变化检测。protocol.cpp 为有效视觉同时间戳编码布尔在场与有效位，失效时只编码 vision_valid=false。离线验证覆盖 JSON 值及时间，未实际连接云。
- **PRESENCE_UNKNOWN_HANDLING PASS（固件和主状态）**。初始、主动失效及自采集满 2000 ms 均清空确认，保留帧号不代表有效。恢复后重新累计。vision_valid 不由 presence 非零推导。行为另需有效稳定重量，750 ms 过期或不稳定时可保留 PRESENT 而行为 UNKNOWN。VIS04 behavior_view().pet_present 是行为关联枚举，行为失效返回 Unknown。整机 VisionReport.raw 与 @V4 原始在场取视觉快照，独立于行为。规则 A 的 EATING 需有效在场及碗重低于 5 g，单独在场不能推导 EATING。已发布事件代表当时状态，当前快照另作失效判断。
- **C 线详情修复待接收**。data.live 对属性与有效位做同时间戳配对，主页对无效或过期值显示未知。但云可能保留上一次 pet_present。原首页展开的原始属性详情在 30 秒过期前仍会把失效前的值显示为检测到或未检测到。已在隔离导出树验证 [最小补丁](../../tools/integration/presence-live.patch)，保留原始值并给未通过配对的历史项加标记。未修改 C 工作树或部署小程序。未收到新有效位的断线区间仍受客户端刷新和新鲜度策略限制。

## 回归证据

在集成工作树执行 python3 -B tools/integration/presence_live_test.py，需要本地 W1 归档、C 线提交、ESP-IDF cJSON、主机 C++ 编译器和 Node。该入口先运行 presence_test.py。临时主机编译使用实际 ROI、状态、VIS04、统一视图和协议源码，从正式代码抽取 cloud_task 的 read 和 monitor 的 @V4、@D1 输出体。时钟、硬件和串口为模拟。W1 只使用实测三态分布，负例模拟没有重建原始图片或称重。其余状态均为合成输入。

共 1889 次快照及 OneJSON 断言，包括 1866 次 W1 分布负例，另测初始未知、进入退出、在场但不进食、行为无效、重量与视觉分别超时、相机故障和恢复。C 线模拟最新属性保留、7 组页面状态及原 live_ui.js 均通过。仅修正补丁在隔离副本生效。见 [实测输出](evidence/int01b-presence.txt)。

未改固件源码、行为规则、执行器、APP、部署 ZIP 或恢复白名单。未接触 COM17。无需重建。
