# GPIO1 关断首次读回调查 · 2026-12-26

**工程判断**　最先调查紧邻清零的输入采样与 PAD、Q4 栅极有限放电时间的叠加。已确认采样次序与读回差异，尚未确定阈值穿越时刻或根因。关断首读 FAIL，B1 HOLD，B2 BLOCKED。保持独立物理隔离，不复位清锁，不重试。

## 证据和界限

[两组原件与时序](r3-211553.md) · [日志复算](../logs/r3-211553-verify.py) · [离线复核输出及关键反汇编](../logs/gpio-offline.log) · [设计](h05b1-gpio-diag-design.md)。复算 8 个控制帧与 JSON、18 个命令和 446 字节一致。真实版一次 GO、500 ms 请求、软件窗口 501.558 ms、11/11、最大 55.768 ms，无缺号、控制丢帧或写超时。21:15:53 组内 tx_fail=285、log_drop=287 未增长。故障先于主机 STOP。LED3 目视约半秒，MG996R 拔离。输出有响应，轨压、纹波和物理关断未知。

[R2 002012 第 44、58 行](../logs/H05-B1-PWR-R2-20261223-002012-016142.log) 同样 high_read=1、low_read=0、end GPIO1=0，508.963 ms、11/11。R2 未采首次 OUT，不能推断两个事件物理原因相同。[R3-DRY](h05b1-r3-field.md) 的 delayed 是人为注入，不能用于估算真实传播时间。真实帧 inject=0。

## 实际执行链

核对 v5.5.4 既有 deploy-H05-B1-PWR-R3/{sdkconfig,petfeeder.map,petfeeder.elf}，MAP 选入 libservo.a(usb_r2.cpp.obj)。ELF SHA256 2990a0649245a2395be67f5f8df83472cd1cbfd7d868993a5692285c03d41350。重新 objdump 提取与[原归档](../logs/H05-B1-PWR-R3-gpio.asm)逐字节相符。addr2line 校验内联链。以下为 CPU0 tick 中到期路径，左列为十六进制 PC。

```asm
4037bb50 call8 esp_timer_get_time
; bb5f..bb9a phase, deadline, lease
4037bba9 movi.n a9,2
4037bbb1 s8i a10,a8,0       ; requested=false
4037bbb7 memw
4037bbba s32i.n a9,a11,0    ; W1TC
4037bbbc memw
4037bbbf l32i.n a8,a3,0     ; IN first
4037bbc1 memw
4037bbc4 l32i.n a2,a4,0     ; OUT second
4037bbd2 call8 esp_timer_get_time
; ... capture, state, fault, conditional retry
4037becc l32i a8,a1,72      ; saved (IN | OUT) & 2
4037becf bnez.n a8,4037bed4
4037bed4 j 4037c7e3
4037c7ed l32i a10,a1,68     ; saved W1TC address
4037c7f0 movi.n a9,2
4037c7f2 memw
4037c7f5 s32i.n a9,a10,0
4037c7f7 addi.n a8,a8,1
4037c7f9 s32i a8,a7,132     ; retries
```

W1TC 和 IN 之间仅一条 MEMW。IN 与 OUT 间亦仅一条。没有插入稳定等待。PC 间距表示编码字节，无法据此换算 PAD 或总线延迟。tick 的其他分支也有 W1TC，不可凭地址搜索次数判实际重写次数。编译器跨分支合并尾部，重写由保存的 W1TC 指针和掩码确认。

**执行者的证据限制**　[usb_r2.cpp](../firmware/petfeeder/components/servo/usb_r2.cpp) 87–99、261–339、358–386 和 [power_control.hpp](../firmware/petfeeder/components/servo/power_control.hpp) 108–167、201–221 表明 tick、RX 的 link/check 都能先发现到期。RX 4213adb9 调用 42136e50 的 Guard::link 编译克隆（原归档的符号筛选未收录，本次从 ELF 补提），42136eb6 清、42136ebb 读 IN、42136ec1 读 OUT、42136ed9 取时，42137208 跳到重写块，42137a0a 再写。MAP 25541、28358、48566 行对应 tick、guard、RX。10.002 ms 与 tick 相符，但帧没有 PC 或上下文标签，不能证明一定由某一路执行。两者在 CPU0 以同一 portMUX 串行操作，shutdown 也用锁。TX 输出在锁外，心跳不延长绝对期限。初始化先预清再配置。board/board.hpp 204–218 核对 Deploy 的 I2C 41/42、EN 1、PWM 候选 2，早期板 GPIO1 作为 SDA 的说明不适用于此构建。main/app_main.cpp 103–111、[前次构建审计](h05b1-r3-release.md) 未见另一条有效 GPIO1 驱动路径。不能排除瞬态改配、外部驱动或未采样的复位阶段。

|板端 µs|证据和解释|
|---|---|
|132969506|start_us 是置高前软件取时。enabled 快照 132969516 请求、锁存、输入均 1|
|133471064|触发为 deadline。off_us、first_us、anomaly_us 同用首次 IN→OUT 后的 t。first_physical 是数字 IN.bit1，未注入时 first_input 同源，first_latch 为随后 OUT.bit1。分别为 1、1、0。该时刻不标记写指令|
|首次取时到报告|检查寄存器、撤销令牌和期限、设置冷却、保留首因与位图、锁存 fault，因输入高执行一次安全重写，释放临界区。RX report 重新加锁，复制 184 B Guard，再取寄存器。421385f1 读 IN、421385fc 读 OUT、4213873b 取时，再释放锁、排队和异步发送。期间还可能有调度和其他检查|
|133471086|end 的 at_us，当前 input_level、output_latch、requested_level、GPIO1 均 0，low_now=1。low_read=0 固定描述首读未低。22 µs 是两个读后时间戳差，不能给出精确下降沿甚至严格的 PAD 延迟上界|
|133481066|第二次诊断采样才计 first_low_n=2。10.002 ms 反映采样节拍，报告快照不写入位图|
|133490247 → 133511066 → 133583164|off 回执时刻，最后一次定时采样，最终 status。STOP 计 extra_off=1，不计 retries。五点输入 10000（时间正序，位图整数 1），锁存全 0，rebound=0 仅限已观察范围。最终 fault=1、pending=0、delayed_low，禁止清锁|

## 硬件路径和本地证据

[ESP32-S3 TRM v1.8 第 6 章 pp.473–477](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=475)、[寄存器表 pp.502–507](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=507)。下表路径相对本机 ~/esp/esp-idf/components，S 表示 soc/esp32s3/register/soc。32 位 MMIO，GPIO1 数据掩码 0x2。

|位置及本地行号|含义和限制|
|---|---|
|S/reg_base.h，S/gpio_reg.h 53–75、109、165|OUT 0x60004004，W1TS 0x60004008，W1TC 0x6000400c，ENABLE 0x60004020，IN 0x6000403c。W1TC 的 1 在外设接受写入时清对应 OUT 位，其他位不动。文档未给出 CPU 发起到 OUT 可见的固定周期或 PAD 稳定期限|
|S/gpio_reg.h 7815 起，S/io_mux_reg.h 52–70、95、204|FUNC1_OUT_SEL_CFG 0x60004558=256 选简单 GPIO，ENABLE.bit1=1。IO_MUX_GPIO1 0x60009008=6658 即 0x1a02，功能 1、FUN_IE=1、驱动 2、无内部上下拉、FILTER_EN=0。输出由锁存经路由、使能和驱动器到 PAD。输入来自 PAD 输入缓冲和数字路径，输入输出可同时启用。读 IN 无须再接到某一外设的输入选择器。没有把 SPI 等外设的矩阵延时套用在此处|
|S/gpio_reg.h 321、346–363，S/gpio_struct.h 138–140|PIN1 0x60004078，SYNC1 为 [4:3]、SYNC2 为 [1:0]，bit2 开漏控制。TRM 图 6.4-1 和 GPIO_PINn_REG 两级均为 0 不同步，1 下降沿，2/3 上升沿。实机全部快照 pin1=0，推挽且两级均旁路。可选同步和滤波不能解释为已启用。采样相位、输入缓冲及读事务仍有延迟，未找到本配置固定一或两拍保证。不改同步器。gpio_hold=0，rtc_valid=0 时 RTC 值不可据零判断|
|esp_driver_gpio/src/gpio.c 206–254、347–442、705 起，hal/include/hal/gpio_hal.h 225、239，hal/esp32s3/include/hal/gpio_ll.h 331、354、389–406|标准 set_level(1,0) 经 HAL 写 out_w1tc，get_level(1) 读 in 右移取位。R3 用直接寄存器等效操作，额外读锁存。驱动包装的检查和指令间距不同，不能据函数名推导等待。S/gpio_struct.h 16–20 为 volatile 结构及 W1TC|
|soc/esp32s3/include/soc/soc.h 155、实际 sdkconfig|CPU 默认 240 MHz，APB 标称 80 MHz，约 4.17/12.5 ns 每拍。PM 未开启，100 Hz tick。不是现场测频。更改 CPU 频率会影响指令与 CCOUNT 换算，APB、仲裁及电气时间未必同比变化|
|[Cadence Xtensa LX ISA Summary，MEMW p.490](https://www.cadence.com/content/dam/cadence-www/global/en_US/documents/tools/silicon-solutions/compute-ip/isa-summary.pdf#page=490)|volatile 保留编译器可观察访问，编译器 memory 屏障约束优化，MEMW 约束处理器前后内存访问顺序。不能从其推出外部电压已经越过数字阈值，也没核实桥接写应答至 PAD 的周期数。ISA 网页未核定修订号|
|[ESP32-S3 SoC Errata 在线版表 4](https://docs.espressif.com/projects/esp-chip-errata/en/latest/esp32s3/02-errata-summary/index.html)|未查到匹配 GPIO1 简单输出 W1TC 紧接 IN 返回旧值的官方勘误。不能据此排除时序现象。RMT-897 针对异步时钟条件，另行评估|

## 负载与时间量级

Final_1 工程 SHA256 f33aab402a87af12877543d8b40b1e2c336bfec25f7a4a3aee01b082a3e60911。[提取输出](../logs/gpio-offline.log) 列 SCH_PAGE 3115、3141、3224、3316 及 PCB PAD_NET。GPIO1_BRD 全部焊盘为 U6.3（8527，20 位母座接模组）、R3.2（8275，100 kΩ 至地）、Q4.1（8236，AO3400A 栅）。无独立串联电阻、并联电容或 LED。Q4.2 地，Q4.3、Q5.1、R4.1 同网，R4 100 kΩ 至 VBAT_B。Q5.3 与 U7.1 并联下拉 U15.5。LED3 在输出侧。母座之外的 ESP32-S3-CAM 具体厂版及内部支路未取得匹配原理图，不能由载板排除。相机引脚表不含 GPIO1，无法等同板级无附载。

- [AOS AO3400A 产品页](https://www.aosmd.com/products/mosfets/low-voltage-mosfets-12v-30v/ao3400a)及[数据表 Rev 3.1 p.2](https://www.aosmd.com/res/datasheets/AO3400A.pdf#page=2)给出典型 Ciss 630 pF（VGS=0 V、VDS=15 V、1 MHz）、Qg 6 nC（4.5 V 栅压、15 V 漏压、5.7 A 测试点）。实板栅约 3.3 V，漏极上拉稳态电流约 80 µA，电容随偏置、米勒耦合及 Q5 栅负载变化。Qg/4.5 ≈ 1.33 nF 仅用于敏感性分析，不能与 Ciss 直接相加。实物批次未核定。
- [ESP32-S3 Datasheet v2.2 §5.2 表 5-2 p.65](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf#page=65) 以 3.3 V 域估算，低保证区 ≤0.825 V，高保证区 ≥2.475 V，中间不定，实际切换点未知。引脚典型 2 pF，另有走线、连接器及未知模组支路。28 mA 为驱动 3、VOL=0.495 V 的典型灌电流点。实际 FUN_DRV=2，hal/include/hal/gpio_types.h 124–128 为中档，没有据此认定 28 mA 或固定 20 mA。增强驱动通常缩短容性放电，同时改变振铃与电流，不作修改。
- 主动推挽近似 t=C·2.475/Iavg。假定平均 5/10/20 mA，630 pF 得 312/156/78 ns，1.33 nF 得 660/330/165 ns，2 nF 压力假设得 990/495/248 ns。仅说明亚微秒量级可能相关，无实测上下界。R3 初始约 33 µA，相比主动下拉很小。
- 只有高阻、无其他驱动且忽略漏电时才用 R3·C·ln4，630 pF 约 87 µs，1.33 nF 约 185 µs。复位、ROM 或未供电可能改变 OE、保护钳位与内部上下拉，不能沿用推挽估计。B 接入时 Q4 漏极随 R4、Q5 和供电变化，B 拔离且已放电后漏极摆幅和栅漏耦合改变，Q4 栅仍在。两种情况不能简单等效。

## 根因假设矩阵

优先级指调查次序，不表示概率。末列的 B 离线表示将来通过隔离审核后 B 断开条件能否调查，不是操作许可。

|假设与优先级|支持|反证或限制|缺证与区分方法|示波器 / B 离线|
|---|---|---|---|---|
|H2 高，PAD 尚未进入低区|写后紧读、首高后低、负载量级合理|无电压记录，可能 PAD 已低|量 GPIO1 下降沿、平台及回跳，与同次硬件下降捕获和软件记录对照|模拟定性需 / 部分|
|H3 高，Q4 或模组负载|Gate 直连，Ciss 远大于单脚电容|无显式大电容，主动下拉且并非所有历史窗口都异常|取模组原理图、核实漏极偏置，比较模型与实测 GPIO1、Q5 Gate，B 断开会改负载|量化需 / 部分|
|H1 高，数字输入仍为旧态|IN 与 OUT 分离，采样极早|同步级为 0，且 OUT 后读，不能证明读 IN 时 OUT 已清|同一引脚硬件捕获与 IN 对照，区分已见下降和未见下降。共享数字输入可能共同滞后|最终需模拟参照 / 可|
|H8 优先复核，记录歧义|low_read 和 low_now 可相反，快照非同时，帧缺执行者|日志解析、位图和反汇编一致，未发现字段颠倒|主机复算、事件标记、原始寄存器和时间上下界；首样本只保留位，完整 raw_in 是报告时值|不需 / 可|
|H4 中，总线可见性|首读贴近写，OUT 在后|存在 MEMW，未发现乱序证据或适用勘误|核对总线文档、仅离线对照指令布局，若要证明内部提交需厂商时序或片内跟踪|示波器不足 / 部分|
|H5 低，竞争或配置|tick 与 RX 都能触发，RTC 部分不可读|同锁、配置连续匹配、未见其他目标写者|后续记录执行者、配置变化和其他写者审计，不能只凭快照排瞬态|通常不需 / 可|
|H6 安全优先，外部反灌或强驱动|模组内部及实物漏电未核实|后续低且未采到反弹，不支持持续强拉高|无激励静态隔离电压、实物装配与模组核对，瞬态需波形|持续量万用表，瞬态需 / 部分|
|H7 较低但不能忽略，重写才生效|首次记录至 end 有一次重写|重写前第一次 OUT 已为 0，反对第一次根本未清锁存|不移动重写。独立捕获若能证明重写前已低则排除此例；重写后才低也不能证明因果|需共同时间基准 / 部分|

[离线模型](../tools/deploy/gpio_investigate.py) 以假想时刻构造输入传播、PAD 放电、清零可见时序、重写后才低四种情形，均能生成 IN=1、随后 OUT=0、迟后 IN=0。仅证实观察不唯一。H4 为待验证的可见性假说，不是已证明的总线行为。模型中单纯第一次清锁存失败直至重写会预测首次 OUT=1，与记录矛盾。不能据此取消重写作对照。
