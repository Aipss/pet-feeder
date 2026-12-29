# VIS02 · 只读视觉与猫碗净重推断

## 接口和接入边界

本模块实现用户指定的进食推断 A 和独立观察候选 B。它们均未经行为真值验证。不存在调用动作、修改 NVS、发消息或判断 feeding_demand 的路径。固件默认不接入。集成方在已有单一消费者中持有一个 behavior::Tracker，依赖 behavior_core，仅从同一启动的 system_state 获取按值快照，例见下方。不要持久化 Input 内的引用，也不要通过多个任务并发写 Tracker。

```cpp
// Inside namespace petfeeder. Caller supplies tracker, session, trusted_net and recovering.
const auto v = system_state::read_vision();
const auto b = system_state::read_weight().bowl;
const auto d = system_state::read_dispense();
const auto now = esp_timer_get_time() / 1000;
const auto result = tracker.update({v, b, now, session, session, trusted_net,
                                    d.active || d.recovery_required || recovering});
```

本地同启动可以共用会话号，重启重建 tracker。外部回放必须独立核实两个来源的会话号和时钟。上层负责可信净重和干扰标志，未知去皮、碗被取走或净重不可解释时 trusted_net=false。数据来源不明确时拒绝组成快照。在场与否均先检查数据。活动、恢复、碰碗和干扰状态未知时禁止 B 累积。若此时净重也失去可信度，应同时撤销 trusted_net。保持 A 的输入有效时，干扰标志本身只影响 B。

## 已有实现

- vision_core 用 QVGA 下三分之一半开框 [0,160,320,240)，分数 ≥0.6、交叠占框 ≥0.2。满 5 帧至少 3 次命中进入 Present，连续 5 负退出。重复帧不刷新，达到 2 s 失效。使用确认状态，不使用单帧框。原 CatDetect、DogDetect、相机及状态机保持不变。
- hx711/weight_channel.cpp 的有效标定记录必须同时含 tare、scale。五点中值后可选平滑，默认 alpha=1，克数为 (filtered_raw - tare_offset) / counts_per_gram。校准记录可持久恢复，标志无法证明当前空碗仍在原位。默认稳定窗口 8 点，滤后极差和原始极差换算克数均 ≤2 g。system_state 的 WeightChannelState 到 750 ms 过期。称重采样与摄像头捕获使用同启动 esp_timer 单调毫秒。日志 I 前缀不当成捕获时刻。
- feeding/controller.cpp 先检查使能、时钟、账本、忙碌、故障、冷却、额度、仓碗有效稳定、双秤采样差 ≤250 ms、库存等，自动路径另检查确认在场、访问锁与默认 ≤5 g。默认冷却 30 min，每日 3 次/60 g。D01 仍是模拟仲裁。双秤的 250 ms 不直接用于视觉和重量对齐。

## A 的真值与无效保护

仅在全部校验通过后计算 bowl_low = bowl_weight_g < 5.0f。无容差、无取整、无滞回。

|确认 ROI|0、1、4.99 g|5、5.01、20 g|
|---|---|---|
|Present|EATING|NOT_EATING|
|Absent|NOT_EATING|NOT_EATING|
|Unknown 或输入无效|UNKNOWN|UNKNOWN|

不同会话、时钟回退、负时间、未来时间、帧号逆序、同帧伪刷新、同一称重时刻克数改变、视觉无效、称重原始或克数无效、未标定、未确认净重、非有限值、负重、超过既有 100000 g 上限、不稳定或过期均为 UNKNOWN。视觉与重量绝对时差 >750 ms 拒绝，这是本轮候选限制。重复快照可重读，不改变源时间。无效时给出首个失败原因，bowl_low 不可使用，B 历史清空。Rule A 在 5 g 为 NOT_EATING，自动仲裁的碗重条件仍可通过。不得把 A 变成动作请求或把 EATING 接成自动投喂阻断。

## B 的对照规则

在连续有效 Present 条件下，使用距当前 3000±500 ms 的最近历史点，旧净重减当前净重 ≥2 g 输出 EATING。有效 Absent 且无干扰直接 NOT_EATING。缺窗口为 UNKNOWN。10 点固定环形缓存，每点时间低 32 位及 float 克数，间隔至少 400 ms，短窗口用无符号差处理回绕，完整时间先用 int64 检查。离场、修订变化、帧缺号、视觉间隔 ≥2 s、称重间隔 >1.5 s、活动及恢复均隔断窗口。单步上升 >0.75 g 或下降 >4 g 清窗，当前 B 输出 UNKNOWN。阈值来自工程保守假设，未验证为碰碗检测器。update(input,false) 只计算 A 并清空 B。

B 可能漏掉缓慢、快速或不稳定的真实进食，也可能把外力释放或人工取粮误认为进食。A 在空碗等待时输出 EATING，在仍余 10 g 时输出 NOT_EATING，均符合指定规则。两项计算不等于独立行为证据。

## 主机复核

从项目根在独立构建路径执行。无需 IDF、设备或输入图片。

```bash
cmake -S firmware/petfeeder/tests -B build-vis02 -DCMAKE_BUILD_TYPE=Release
cmake --build build-vis02 --target behavior_test core_test parity_driver feeding_test weight_test
ctest --test-dir build-vis02 --timeout 15 -R '^(native_behavior|native_core|python_cpp_parity|native_feeding|native_weight)$' --output-on-failure
```

behavior_test 输出 SYNTHETIC_SCENARIO CSV。presence 的 0/1/2 分别为 Unknown/Absent/Present。原因值按 behavior.hpp 枚举从 0 顺序递增。无需模型权重、堆、额外线程、等待或驱动。
