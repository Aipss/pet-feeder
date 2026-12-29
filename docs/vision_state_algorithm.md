# S05 多帧视觉状态

参考实现为 [vision_state.py](../tools/vision_debugger/vision_state.py)，仅依赖 Python 标准库。

| 配置字段 | 默认值 | 规则 |
|---|---:|---|
| `window_size` | 5 | 进入确认前必须积满连续合法帧 |
| `enter_required_frames` | 3 | 完整窗口内 ROI 正帧的最少数量 |
| `exit_consecutive_frames` | 5 | 确认存在后触发离开的连续 ROI 负帧数 |
| `stale_timeout_ms` | 2000 | 自最近接受的合法帧起计算，达到该值即过期 |

四个配置均为正整数，进入阈值不得大于窗口长度。

## 输入输出

```python
from vision_state import VisionConfig, VisionStateTracker

tracker = VisionStateTracker(VisionConfig())
state = tracker.update({
    "boot_id": boot_id, "frame": frame_number,
    "valid": roi_result["valid"],
    "pet_detected": roi_result["pet_detected"],
    "pet_in_roi_raw": roi_result["pet_in_roi_raw"],
}, received_monotonic_ms)
state = tracker.get_state(current_monotonic_ms)  # tick() 等价
tracker.reset()
```

- `boot_id` 和 `frame` 是 S01 的 uint32 数值字段，接收时刻以同一单调时钟的非递减毫秒数传入。三个 S04 标志要求严格布尔类型。没有启动标识或帧号的输入进入 UNKNOWN，完整时序确认要求这两个字段同时存在。
- 输出为不可变的 `VisionState`。其中 `pet_detected` 和 `pet_in_roi_raw` 是最新接受的单帧结果，`state` 和 `pet_present` 是多帧结果，`valid` 表示存在合法新鲜数据。无效时两项原始标志及 `pet_present` 均为 false，`boot_id` 和 `frame_id` 可保留最近识别的序号供诊断。
- `window_count` 和 `positive_count` 是当前窗口的样本数和正帧数。`consecutive_negative` 是进入 PRESENT 后的连续负帧数，离开确认当帧仍显示触发计数。
- `reason` 记录状态来源或失效原因，例如 `initial`、`accumulating`、`enter_confirmed`、`present`、`exit_confirmed`、`invalid_roi`、`stale`、`stale_recovery`、`frame_gap`、`boot_changed`。输入格式与时钟错误各有对应原因。S04 原始错误在快照的 `roi_evaluation.error`。

## 时序规则

- 初始化为 UNKNOWN。合法空帧和区域外检测都贡献一个负样本。完整连续窗口达到进入阈值才确认 PRESENT，此前为 ABSENT。ABSENT 表示尚未确认区域内存在宠物。PRESENT 仅表示视觉确认存在。
- PRESENT 期间的正帧清零连续负计数。连续负帧达到离开阈值后变为 ABSENT。窗口继续滑动。
- 输入、S04 结果或时钟无效时，清空多帧历史并进入 UNKNOWN。超时同样清空历史，独立调用 `tick` 或 `get_state` 即可触发。下一帧恢复时重新确认。
- 同一启动周期内，序号差按 uint32 取模。`0` 为重复，`1` 为连续，`2..0x7fffffff` 为缺号，`0x80000000..0xffffffff` 为旧帧或顺序不明确。允许 `0xffffffff → 0` 连续回绕。重复和旧帧通过格式校验后直接忽略，既不计数也不刷新超时。超时或失效后继续保留序号基准，防止旧帧恢复状态。
- 缺号或 boot_id 变化先清空原确认历史。默认配置下，当前合法帧以 ABSENT 开始新窗口。当前帧若无效则保持 UNKNOWN，原因记录为 `invalid_roi`。S01 的 boot_id 是随机数，该判断依赖同一串行流按到达顺序交付启动周期。调用方切换输入源时应调用 `reset()`。

## Headless 接入

实时 Headless viewer 在每个解码包上评估 ROI 并更新状态，在接收循环中主动检查超时。无法解码的包由 S01 解析器统计，后续序号间断或无新鲜输入超时触发保护。每个快照保留原始 JPEG、检测字段和 `roi_evaluation`，增加 `vision_state` 并在标注图显示状态。快照顶层为所保存的帧，多帧状态的 ID 指向状态模块所处的帧。遇到重复或乱序包时两者可能不同。会话摘要记录结束时的状态。旧的 `--stale-after` 继续控制 USB 接收诊断，S05 使用独立的 `stale_timeout_ms`。

通过 `--vision-config path.json` 可覆盖任意配置，省略项沿用默认值。离线快照逐张重置 tracker，每次传入局部时间 0，避免用回放速度或文件排序推断采集时序。连续算法用确定性合成帧和显式时间验证。

## S06 移植交接

将输入映射成 S04 三个布尔字段及端侧序号和启动标识，输出映射成状态枚举、有效标志、诊断计数和原因枚举。用单调毫秒及 uint32 模差实现时间检查和帧序判断。用定长环形缓冲区维护窗口及正计数，从单一任务更新，供其他任务读取一致的快照。即使采集任务不出帧，也要定期检查过期。移植时复用 Python 测试向量，验证缺号、回绕、重启和过期边界。后续投喂逻辑另行组合重量与执行器安全条件。

[测试证据](../logs/s05_tests.log) · [离线冒烟](../logs/s05_smoke.log)
