# ACTUATOR-02A · GPIO1 隔离诊断审核 2026-12-27

**RELEASED 仅限同板、同接线、B 电池与 MG996R 全程拔离、人工一次 GPIO1 数字激励。** 采用 100 ms 软件目标。现场运行 NOT TESTED。B1 动态电源 HOLD，B2 与真实运动 BLOCKED。旧 ACT01 封存包、CLIENT2 和旧授权均不适用。

[Windows 操作与异常处置](../tools/actuator02/windows/README.md) · [ZIP](../dist/windows_flash/PetFeeder-ACT02-GPIO-DIAG.zip) · [SHA256](../dist/windows_flash/PetFeeder-ACT02-GPIO-DIAG.zip.sha256) · [原始 R3 结论](r3-211553.md)

## 最小现场审核表

|检查|结论和界限|
|---|---|
|静态隔离|BATTERY_B_STATIC_ISOLATION = PASS。[用户万用表报告](../tools/actuator02/windows/isolation.csv) 中 U4.2 5V_SERVO、C40.1 VBAT_B、R3.2 GPIO1、R4.1 Q5 Gate、Q5.3 ENA_B 均为 0 V。B 和舵机拔离，USB 和逻辑供电维持原状。型号、分辨率、断电时长未报。不要求重复测量。|
|接线与监督|操作前目视确认 B 插头与舵机线拔离，U4 空，无表笔、外部激励和反向供电。保持 H6/H7/H8 等原状。可立即物理切断主控所有供电，现场有人，无宠物、无粮。变化或不能确认则停止。|
|故障留证|保留 B1-500.used、旧包与 [12 月 26 日原始记录](../logs/r3-211553.sha256)。第一次 esptool 读回就可能复位，R3 RAM 锁存随之消失。人工明确接受此次换版复位。新启动无故障不能冲销旧故障。|
|部署|同一 Windows 用户，COM17 独占，历史 VID/PID 与序列号摘要一致。先离线校验，再逐项操作。仅写 app，重枚举后单独查 status。必须 PRISTINE OFF、GPIO1=OUT=0、GPIO2=input_pd、config_ok=1、fault=0、无通信异常。|
|诊断和退出|屏幕随机数只用一次。保留 rx.log、io.jsonl、summary.* 或 failure.json。输入错误、断联、锁存、复位、无最终回执或异常读回均结束本次，不重试。LED3 意外亮起、发热或异味优先安全物理断电。全过程及结束后保持两处隔离。|

**模组支路评估。** U6.3、R3.2、Q4.1 同网。旧板同一 GPIO 已有 501.558 ms 软件窗口的高低读回记录。本版由独占的 GPIO1 控制路径写入，启动配置、持续巡检和首次截止均检查。没有发现相争输出的证据。缺少匹配模组内图仍有不确定性，结合本次静态结果和两处物理拔离，未构成本次短时独立诊断的额外阻塞。换板、改线或发现外部驱动即撤销此结论。不能据此证明无瞬态反灌、无模组负载或带电关断可靠。Q4 耦合、测量支路、U3 双电源中间电位仍有不确定性，失电不依赖 U7 主动钳位。详见[隔离网络](h05b1-gpio-diag-design.md)和 [TI U3 隔离条件](https://www.ti.com/lit/ds/symlink/sn74lvc1t45.pdf#page=14)。

## 固件和客户端证据

- [独立覆盖层](../tools/actuator02/stage.py) 复用 R3 与 ACT01 补丁，保留正式固件源码。启动先预置 GPIO1 LOW，再配置数字输入输出。GPIO2 在应用中只配置为下拉输入，巡检 IE、OE、路由、上下拉、保持位及输入值。RTC 时钟门控时 RTC 分支有限可见。无法从 ELF 证明 ROM 到应用全程无瞬变。没有 PWM、供电测试、自动标定或喂食入口。GPIO1 仍直接连 EN，软件无法探测物理隔离。
- 仅新协议的人工 ARM、随机挑战、匹配确认可激励。板端 15 s、客户端 14 s，开机无动作。本次取已有许可范围最短的 100 ms，CPU0 100 Hz tick 和 RX 独立检查绝对期限。停止命令及 ETX 独立有效。USB 断联检查和 130 ms 租约保留，租约长于本次目标，心跳不能延长期限。tick 调度和中断延迟会带来偏差，无独立硬件断路保证。固件每次启动至多一个挑战，客户端另有跨启动的一次性本机标记。禁止重启重试、换用户或删除标记。
- [ELF 反汇编](../logs/actuator02/audit.txt) 中 tick 截至首次 IN/OUT 的 46 条指令操作码与 R3 相同。tick 与 link 均保留 W1TC、MEMW、IN、MEMW、OUT，原时间戳在读后。首次异常仍锁存，IN 或 OUT 高即按原路径重写。新采样入口在安全处理之后。IRAM 内最多四对 CCOUNT/IN/OUT/CCOUNT，静态块 120 B，再见高立即重写、锁存并退出短序列。后续四次 tick 保存实际时间。无诊断延时、分配或同步打印进入首次关断。最坏执行时间仍待现场验证。
- 客户端保留首次配置谓词和原始帧，区分 ISR/TASK。p0 为短序列相对零点，32 位同核差值除以 240 得 µs，和 first、t1–t4 板端时间分别显示。首个观测 LOW 只说明读到低，无法分离自然回落与重写贡献。异常与证据不足不解锁。结束保留独立 STOP 回执，允许查询最终状态。[示例](../logs/actuator02/SIM-transient.log) 是虚拟数据。
- [IDF 5.5.4 构建](../logs/actuator02/diag-build.log) 的 app 2,980,736 B，DIRAM 159,631 B，DIO/80 MHz/16 MB。[布局](../logs/actuator02/partitions.txt) 与 R3 相同。包内 0x0 bootloader 和 0x9000 分区表只供核验。先读回并核验历史表和 R3 应用摘要，唯一写入为 0x10000 factory。保留 0xA000 的 20 KiB NVS 及 0xF000 PHY 区。称重以 NVS_READONLY 加载，未链接标定写入和清库入口。未读取现场 NVS。
- SOFTWARE PASS 见 [26 项 R3 回归](../logs/actuator02/ctest.log)、[虚拟串口和七类寄存器注入](../logs/actuator02/field-host.log)、[13 项解包自测及篡改拒绝](../logs/actuator02/package.log)、[模拟部署顺序](../logs/actuator02/mock-flash.log)、[旧档摘要](../logs/actuator02/history.log)。未运行 Windows、实际 COM17、现场烧录和 GPIO 激励。

## 后续 PWM 数字测量 · BENCH CANDIDATE

[独立实现](../tools/actuator02/capture/main/capture.cpp) 与 [S3 链接结果](../logs/actuator02/capture-build.log) 只用于离线评审，空 app_main，无开机动作，未装入 GPIO 包。外部调用方仍须独立负责激励许可和截止。

|途径|能观测的量及限制|
|---|---|
|GPIO2 同时输入|引脚所有者可用 gpio_input_enable 仅开 IE，必须保持输出矩阵及上下拉，回读 GPIO_IN 得 PAD 逻辑值。轮询可能漏首末边沿。|
|首选 MCPWM Capture|GPIO2 PAD 输入矩阵送 group 0 CAP0 上升和 CAP1 下降，事件硬件锁时。要求所有者提前打开 IE，已配置 LEDC 低速通道 1、空闲低、两个输入路由未占用。固定 IDF 5.5.4 以 gpio_num=-1 跳过驱动改引脚与上下拉，仅接入两个输入选择器，检查 mux、OE、输出路由与保持位，退出恢复选择器。保留相机 GPIO15 LCD_CAM XCLK 及 timer0/channel0，PWM 仍规划 timer1/channel1。|
|RMT RX|可测连续电平时间，默认接管引脚复用、输入并打开上拉，loopback 可改输出使能。1 MHz 的 15 位时长可容纳约 18.5 ms 低段，80 MHz 单段不足。须处理空闲阈值和尾段。|
|GPIO 中断配定时器、PCNT|中断时间戳有延迟、抖动和丢边沿风险。PCNT 辅助核对边沿总数，不能单独给脉宽。|

参照 [Espressif MCPWM](https://docs.espressif.com/projects/esp-idf/en/v5.5.4/esp32s3/api-reference/peripherals/mcpwm.html) 与本机 IDF components/esp_driver_mcpwm/src/mcpwm_cap.c、esp_driver_gpio/src/gpio.c、esp_driver_rmt/src/rmt_rx.c。候选要求 80 MHz APB，名义步长 12.5 ns，精度待测。先低位布防，按已知 3–15 帧核对高宽、周期和边沿顺序，关停后至少再留一整帧安静期。静态 40 事件，结束时检查总窗 ≤500 ms、首末低、数量、溢出和容差。此检查不能代替驱动超时。丢边沿、同类事件覆盖、共用时钟误差无法完全排除。已过 5,213 个有效与 62,556 个负向合成用例，实物未测。

LEDC 配置仅代表期望值。PAD 数字捕获无法证明 R12 后 U3.A 的模拟电平、U3.B 或 U4.3 的 5 V 波形。需要 U4.3 对 U4.1 的 5 V 兼容外测，最少借用满足电压范围的逻辑分析仪查周期、宽度和首末脉冲，验证幅值及供电动态则需合适的示波器或等效记录仪。禁止把 5 V 直接接入 ESP32-S3。

## 真实运动前的剩余证据 · 本次不授权

1. 审查隔离诊断原始记录，首次 HIGH 即使后来见 LOW 也须处理。独立复核有效关断判据与故障保护，另行审核带电版本。禁止本包接 B。
2. 后续仅在重新批准的空载电源试验中，确认独立 B 物理切断方式，保持舵机拔离，不绕过 U7/ENA_B，不复用旧令牌、不延长原 500 ms 目标。尽量一次同步记录 EN 与 U4.2 对地的默认关闭、建立、平台、撤销、残压及实际放电时间。设计约 4.99 V，估算 RC 约 0.642 s，仅供选记录时窗。按实际采购舵机允许电压判定。普通万用表可核对稳态或残压，无法证实整个 500 ms 波形及尖峰。[电路依据](h05b1-r3-power.md)
3. 单独审核受控负载，按实际启动电流资料和板级降额选择限流电子负载或足额功率电阻，由低到目标分级、限能量，记录压降、恢复、电流和温升。检查 F1、D5 SS54、L4、细长 PH 走线与 U15 散热。[TPS5430 芯片额定值](https://www.ti.com/lit/ds/symlink/tps5430.pdf) 无法保证整板能力。不得以堵转验证。
4. 另审无舵机 PWM，验证 GPIO2 PAD 和 U4.3 后才评估 B2。实机空载首动须独立许可、固定本体、卸舵盘与挡板、能立即断电。1500 µs 仅候选。停止 PWM 或断电均不能证明翻板已关。
5. 后续 ROTARY_FLAP_GATE 的开口约 70×50 mm，70×50×3 mm 板未打印，可能外覆盖。右侧舵机向上向外翻，白板为仓底，下方是秤。先核实黑框与称台承力、摩擦和线束外力，关门后等双秤稳定。本轮不变更仿真。
