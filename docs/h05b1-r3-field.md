# H05-B1-PWR-R3-DRY 实机回传复核 · 2026-12-23

**Windows COM17 正常通信、原七项通信注入、delayed 注入与故障后诊断通过。stuck、rebound 未执行。B1 电气仍暂停。** 结论限于本次日志。所有控制帧型号均为 H05-B1-PWR-R3-DRY，沿用 @R2 帧头。没有真实电源授权与 GO 命令。

原始文件共 10 对，[SHA256](../logs/r3-field-221623.sha256) · [逐组复核结果及行号](../logs/r3-field-221623.txt) · [离线核验脚本](../logs/r3-field-221623-verify.py)。使用 IDF Python 在项目根目录运行 `python -B logs/r3-field-221623-verify.py`。以已交付解析器检查 79 帧，逐字段与 JSON diagnostics 一致。解析 6119 次主机写入，按实际换行展开得到 6143 条命令、180295 字节，逐文件末尾与板端累计 cmds、rx 相符。全部组主机写超时为 0，控制帧未见混行或截断。控制快照 at_us 单调增长，无明显重启迹象。此处校验了本地包和记录的型号，未从设备读取 ELF 指纹。

## 正常与注入分开验收

[21:59:05 初始状态](../logs/H05-B1-PWR-R3-20261223-215905-490919.log) 第 35 行 state=off、fault=0。[21:59:39 套件](../logs/H05-B1-PWR-R3-20261223-215939-229699.log) 的 4 轮均为 60000 ms 请求。每轮主机序号 1–1499 与板端 beats、valid、seq 一致，invalid=missing=0，原因均为 deadline，五点均读低。全套 5996/5996，最大间隔低于 90 ms 性能目标。130 ms 保护期限不变。

|轮次|原始 end 行|模拟窗口 ms|板端最大间隔 ms|
|---|---:|---:|---:|
|完整 1|1655|60009.856|63.221|
|完整 2|3317|60002.731|62.772|
|完整 3|4980|60007.061|62.499|
|低日志|6488|60007.549|62.701|

[22:04:33 通信故障套件](../logs/H05-B1-PWR-R3-20261223-220433-014293.log) 七项均符合预期。silent 和 late 记录 heartbeat_timeout，最大间隔分别 136.990、134.738 ms，后者额外拒绝迟到心跳。stop 为 manual_stop，wrong 和 duplicate 为 invalid_request。queue 峰值 4、拒绝 8 条，29/29 有效，间隔最大 47.859 ms。stall 设置 TX 延迟 250 ms，29/29 有效，间隔最大 63.473 ms。queue 丢 2 条、stall 再丢 5 条控制回复，累计 lost=7。物理 USB 拔插不在本套件内，仍 BLOCKED。

完整套件内 tx_fail 保持 136，lost=trunc=0。低日志时 log_drop 增加 150。七项套件内 tx_fail 保持 252。跨文件累计 tx_fail 从首帧 64 到末帧 1918，log_drop 从 64 到 2068，增长集中在采集间隙，不能据此判定物理掉线。普通日志有片段或旧消息，例如初始第 2 行、221553 第 1 行。全程观测最大 service_us=11509、backlog=64、tx_us=10020，RX/TX 最低栈余量 1920/2448 B，内部堆最低 50391 B。关断证据需独立于 USB 回复。

## 为什么后续四次提前结束

[22:12:40 delayed](../logs/H05-B1-PWR-R3-20261223-221240-584248.log) 第 8 行一次写入 start、inject delayed、STOP，模拟窗口为 78 µs。第 10、12、14 行依次为 1、4、5 次采样。ID 3423674116，trigger=manual_stop，reason=gpio_readback_fault。first_input=1 为软件注入，first_physical=0、first_latch=0、input_bits=1、latch_bits=0。首次记录 841245100 µs，第二点 841251057 µs 读低，相差 5957 µs，仅反映模拟序列与下一 tick 的时刻。末点 841281057 µs，retries=0、rebound=0。首次故障持续锁存。

|时间|意图|实际结果|
|---|---|---|
|22:15:24|stuck|仅 status，未开始|
|22:15:44|rebound|仅 status，未开始|
|22:15:53|再次 delayed|仅 status，未开始|
|22:15:57|status|成功读取锁存|
|22:16:18|STOP、status|第 7 行 off_applied=1、low_now=1、fault=1，extra_off 从 1 到 2。第 9 行首因和采样仍保留|
|22:16:23|再次 stuck|仅 status，未开始|

[客户端](../tools/deploy/power_r3.py) 第 120–124 行在启动前要求 off 且未禁止授权，四个 completed=false 均在此处返回 DRY not ready。均未发送 start 或 inject，不能计作板端实际拒绝新启动命令的试验。故障锁存后读取线程仍工作，STOP 不清锁。最后一帧仍为同一 ID 和原始时间。禁止为补测复位清锁。

全部 79 帧的 GPIO1 requested_level/output_latch/input_level 均为 0，输入和输出使能位为 1，功能 1，矩阵 256，hold=0，驱动编码 2。GPIO2 均为 input_pd、输入低、输出禁用。rtc_valid=0，RTC 复用值不可判读。rail=unknown。无真实下降沿、ENA_B 或 5V_SERVO 电测，不能由这次注入判断 R2 首读故障或 LED3 未亮的原因。

## H04 共存与另行记录的异常

正常套件中 Vision 有效帧报告 140–520，ROOM/TANK 的 parsed 从 60 增至 232/233，bad=0。OLED 有 17 条任务栈报告，Hopper、Bowl 各 168 条 DATA 有效，累计 timeout 各为 1 且未递增。低日志窗口不凭缺少普通日志推断外设状态。220433 第 84–99 行的四组 STATUS / PARAM 均与用户基线相符，Hopper 7 / −537613 / 405.24，Bowl 12 / 457542 / 388.64。未见标定命令。

**正常套件结束后出现独立的外设异常。** [221553 日志](../logs/H05-B1-PWR-R3-20261223-221553-137511.log) 第 3–4 行板端日志时间 1029333 ms 报 SSD1309 valid=0、display write failed。第 6–7 行 1029433 ms 两路 weight_valid=0、weight_g=nan。Hopper timeout 由 1 增至 2，error=3 为 Timeout。Bowl fault 由 0 增至 3，error=4 为 Protocol。100 ms 是报告间隔，无法还原故障起始顺序。称重 fault 是累计计数，与电源故障锁存分开。见 [RawStats](../firmware/petfeeder/components/hx711/raw.hpp) 与 [WeightError](../firmware/petfeeder/components/system_state/weight_state.hpp)。[221618](../logs/H05-B1-PWR-R3-20261223-221618-487630.log) 第 4–5 行和 [221623](../logs/H05-B1-PWR-R3-20261223-221623-621625.log) 第 5–6 行两路读数重新有效，error=2 表示 None。未见 OLED 恢复确认。Bowl 的重量变化已出现在更早的 221524 第 17 行，不能据此推定标定改变。

Final_1 工程 PAD_NET 第 8287–8288、8301–8302、8464–8467、8591–8622 行显示，OLED 与 HX711 的供电分别经 R5、R7 来自 3V3_PER，U11、U12 共享 PER_READY。若排查可先核对当时的供电操作与已有观察。没有对应的电压或 PER_READY 反馈，不能仅凭日志判定供电跌落、接触异常、GPIO 注入或软件调度为原因。
