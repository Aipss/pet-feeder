# H05-B1-PWR-R3 真实电源版放行审核 · 2026-12-24

**有条件放行一次人工授权、MG996R 物理断开的空载 500 ms 诊断。B1 动态电气验收待验证。** 未发现需要更改封存固件的实质性安全问题。必须具备独立物理切断手段，先复核实板、默认关闭、外设与测量布置。出现异常立即独立切断执行器供电。任何一次尝试结束后均停止，先审日志和电测，禁止重试、延时档、B2、PWM 和投喂。软件不保证 CPU 停顿、复位瞬态或硬件故障时的实际断电。

[单次放行 ZIP](../dist/windows_flash/H05-B1-PWR-R3-500MS-ONCE.zip) · [独立摘要](../dist/windows_flash/H05-B1-PWR-R3-500MS-ONCE.zip.sha256) · [Windows 操作单](h05b1-r3-500.md) · [测点图](r3-pad-map.pdf) · [测量表](r3-500-measurements.csv)

## 1　现场证据与适用范围

两轮静态测量由用户汇总，未提供分轮原始波形或仪表型号。B 路静态供电及默认关闭均 PASS。数值记录在测量表的历史列，动态列保留空白。

|位置|实测|判定范围|
|---|---:|---|
|BAT_A、BAT_B|8.03、8.01 V|两路电池端静态读数|
|02 CN2.2、03 F1.2、06 C40.1|各 8.01 V|B 路输入、保险后和 VBAT_B 静态有电。带载压降未测|
|07 R17.1 U7 INA+|0.471 V|8.01/17 ≈ 0.4712 V，符合分压，超过 [TLV6700 典型上升阈值](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) 0.400 V。尚不能直接证明 OUTA 已释放|
|08 U6.3 GPIO1、10 R4.1 Q5 Gate|0、7.92 V|符合 Q4 截止、Q5 栅极上拉。约 90 mV 差值可能受仪表输入阻抗影响，未确认，不列为故障|
|11 Q5.3 ENA_B、16 U4.2 5V_SERVO|各 0 V|符合默认关闭，未涵盖使能或撤销时的过程|

[Final_1 网络和器件核查](h05b1-r3-power.md) 的测点编号继续沿用，历史暂停说明以本记录限定范围为准。[R2 首次 500 ms](h05b1-r3-audit.md) 的软件窗口为 508.963 ms、心跳 11/11，首次 low_read=0、后续低且锁存。16 µs 只是两次软件时间戳之差。LED3 未见点亮不能反推出轨压。GPIO1 下降沿、首次异常根因、ENA_B 释放、输出建立及撤销后的实际衰减均待同步电测。不能用 DRY 或静态 PASS 消除 R2 故障记录。

用户确认 221553 的 OLED 与双 HX711 近同时失效来自主动关开总电源。两路称重恢复，OLED 实屏待现场确认。人工基线按 revision、zero_offset、counts_per_gram 记录为 Hopper 7 / −537613 / 405.24，Bowl 12 / 457542 / 388.64。未重测、去皮、标定或写入。

## 2　为何允许这一次

[十对实机回传](h05b1-r3-field.md) 与[离线核验](../logs/r3-field-221623.txt) 确认 DRY 三轮完整负载与一轮低日志各 60 s，5996/5996，最大 63.221 ms，无主机写超时或缺号。七项通信故障注入通过，queue 和 stall 分别丢 2 与 5 条控制回复，另有普通日志写失败。delayed 为板上模拟，首异常保留、故障锁存、查询与重复 STOP 通过。物理 USB 断开重连 BLOCKED，延期至独立供电。

**stuck 与 rebound 实机未执行，不阻断本次受限诊断。** 四次预检因既有锁存停止，未发出新的板端 start，未直接覆盖板端故障后重授权拒绝。两种模式在双角色主机寄存器模拟中通过。关键依据为真实关断先写 LOW，再采样分类，分类不参与是否关断的决策。首次异常仍锁存，后续采样不延长窗口。模拟注入仅在 DRY 编入，不能验证外部电路持续高或回跳时能否物理关断。风险控制依靠空载、现场独立断电和只做一次。缺少上述条件则暂停。本次不批准真实故障注入或扩大范围。

## 3　现有镜像审计

核对 [R3 原归档](../dist/H05-B1-PWR-R3-review.zip)、[原摘要](../logs/r3.sha256)、[源码差异](../logs/r3.diff)、两个既有构建目录及 ELF。[本轮审计日志](../logs/r3-release-audit.log) 记录 SDK、源文件摘要、构建配置差异、分区、符号和调用点。现有应用组件、main、测试、构建脚本与依赖锁同 R3 交付快照一致。独立 objdump 结果与[真实版](../logs/H05-B1-PWR-R3-gpio.asm)及 [DRY](../logs/H05-B1-PWR-R3-DRY-gpio.asm) 归档逐字节一致。未重新构建。

|核查项|证据及限制|
|---|---|
|构建与 USB|ESP-IDF v5.5.4，两版 sdkconfig 仅 CONFIG_PF_R2_DRY 不同，PF_R2_USB 与 PF_R3_DIAG 均开启。UART0 主控制台，无辅助控制台。[usb_r2.cpp](../firmware/petfeeder/components/servo/usb_r2.cpp) 唯一驱动安装、读、写调用点。驱动 RX/TX 各 2048 B，RX 静态 3584 B、CPU0 优先级 6，TX 静态 5120 B、无绑核优先级 5。有界称重、控制和日志队列，TX 在锁外写。控制回复可丢|
|启动与引脚|app_main 调用 initialize，GPIO1 先预写低再配置输入输出，GPIO2 下拉输入且禁止输出。初始化后再清低检查。[寄存器检查](../firmware/petfeeder/components/servo/gpio_diag.hpp) 核对功能、矩阵、使能、上下拉及 hold，RTC 门控时报告有效性。requested_level、output_latch、input_level 分列。应用审计不能覆盖 ROM 阶段或实物电压，rail=unknown|
|真实与模拟|同一 Guard、[解析与分流](../firmware/petfeeder/components/servo/usb_protocol.hpp)、递增心跳序号及重复拒绝。DRY 无 GPIO1 置高代码，真实版在授权确认路径 0x4213a486 加载 W1TS 地址、0x4213a491 写入。真实版无模拟注入入口。ELF 未发现 LEDC、舵机控制、正式投喂及云投喂符号路径。H04 功能保留|
|授权与期限|[power_control.hpp](../firmware/petfeeder/components/servo/power_control.hpp) 仅 off、无锁存且冷却结束可申请，15 s 一次性随机挑战。GO 后截止时间取请求与 1980 ms 较小者，合法心跳只续 130 ms 租期。关断清令牌和两项期限，真实使能关断后至少冷却 2 s。100 Hz 检查有离散粒度，绝对软件期限不代表精确物理脉宽|
|独立关断|CPU0 tick 在 IRAM，真实 0x4037bb44，DRY 0x4037bb40。到期路径在短临界区写 W1TC 0x4037bbba，memw，读 GPIO_IN 0x4037bbbf 和 GPIO_OUT 0x4037bbc4，再于 0x4037bbd2 调单调时钟。tick 直接调用仅临界区函数和计时，未调用 USB、日志或等待普通任务。TX 阻塞不构成关断前置条件。中断延迟、锁争用和 CPU 停顿仍有局限|
|诊断与锁存|首次样本后由 tick 再采四点，首次输入高、锁存高或配置异常即锁存。安全重写另计 retries，重复 STOP 记录 extra_off，保留首因及首样本。状态和关闭在故障下可用，无软件清锁。off_applied、low_now、fault 分别代表执行关闭、当前输入和故障状态|
|称重及 NVS|三个写入区段避开 NVS 0xA000–0xEFFF 和 PHY 0xF000–0xFFFF。两版分区表相同。[称重启动](../firmware/petfeeder/components/hx711/weighing_task.cpp) 只读加载 hx_deploy_f，原人工标定写入能力仍存在。放行入口无称重写命令，不打包称重工具，不执行擦除或改标定。现场 NVS 内容未回读|

## 4　封存一致性及放行边界

|项目|SHA256|
|---|---|
|新放行 ZIP|faf6e022435015789ceddc527474952582256b0a02038da8193994bc38ae4969|
|原真实版 ZIP，保持 sealed|dd541e7b03211aa559e063a5dea98d0439d1d3d18a20bac5f5c1dbdfda95832f|
|原 DRY ZIP|f5227a437f3f1b35c731730198e2e1cc6567add1954b861e75da8acfba10ea89|
|真实版 ELF|2990a0649245a2395be67f5f8df83472cd1cbfd7d868993a5692285c03d41350|
|0x0 bootloader.bin，22272 B|15c58e07fe33f0fc478f3589fc2003ae07a7f6ee7e3f3507590498a54d62b43a|
|0x9000 partition-table.bin，3072 B|0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e|
|0x10000 petfeeder.bin，2989520 B|d1540c4d9080ad09b36eef822b4d3437259a4ac646dc2adc59df529e5328b4fe|

在 Windows ZIP 所在目录先执行，成功后依次使用[操作单](h05b1-r3-500.md)。放行包内也有同一份 README、测点 PDF 与 CSV。

```powershell
$expected = 'faf6e022435015789ceddc527474952582256b0a02038da8193994bc38ae4969'
if ((Get-FileHash -LiteralPath .\H05-B1-PWR-R3-500MS-ONCE.zip -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) { throw 'STOP - ZIP mismatch' }
```

原 ZIP 只附 ELF 摘要，未内置 ELF。现有 ELF 的实算摘要与历史记录、新旧 manifest 及应用 BIN 内嵌 ELF 摘要均一致。新包三段 BIN 与封存真实版及既有构建文件逐字节相同。DRY 与真实版 bootloader 和应用各自按原摘要核对。[完整性记录](../logs/r3-release-integrity.log) 包括历史包、原始日志及审查归档文件。

新包由 [package_release.py](../tools/deploy/r3_release/package_release.py) 独占新建。具备独立 [flash.ps1](../tools/deploy/r3_release/flash.ps1) 与 [b1.py](../tools/deploy/r3_release/b1.py)，只支持 COM17，保留封存客户端两文件原字节并移至 client 子目录。更新元数据、校验表、操作与测量文档，未沿用通用烧录及采集脚本。原包拒烧逻辑未动。新入口不传入任意时长，交互确认后在申请前独占创建 B1-500.used，之后本目录拒绝再次申请或烧录，保留状态与关闭。固件仍保留原有 100–2000 ms 人工协议，单次与 500 ms 边界由本入口及本次人工许可约束，无法跨目录、跨主机或跨复位强制。严禁绕开。

[26 项 CTest](../logs/r3-release-ctest.log)、[9 项解包离线测试](../logs/r3-release-package.log)、[Linux PTY 与模拟写超时](../logs/r3-release-pty.log) 通过。测试覆盖封存一致性、损坏拒绝、参数与交互限制、错误令牌、重复申请、缺失证据、故障后查询及 STOP、串口无响应和不完整回复。内存模拟只验证协议与客户端分支。未在 Windows 执行 PowerShell、访问 COM17、烧录、复位或真实使能。以上不能证明 Windows 驱动、ESP32 硬件及电气链路动态正常。
