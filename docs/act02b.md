# ACTUATOR-02B · 2026-12-29 现场交付

仅 [PetFeeder-ACT02B.zip](../dist/windows_flash/PetFeeder-ACT02B.zip) 放行同板人工一次 GPIO2 PAD 数字采集。实际 Windows、GPIO2 和捕获性能 NOT TESTED。B 电池和 MG996R 全程物理拔离。此前 GPIO1 实验的单次许可已经用尽。[操作说明](../tools/act02b/README.md) · [包摘要](../dist/windows_flash/PetFeeder-ACT02B.zip.sha256)

## 放行依据与边界

- 原板五点静态 0 V 结论保留。重新解析 [Final_1 网络](../logs/act02b/net.txt)，GPIO2 经 R12 到 U3 的 A 口，A 电源和 DIR 在 3V3_BRD，B 电源在断开的 5V_SERVO 侧，U4 空，R19/R20 下拉。沿用[既有 U3 电气审查](h05b1-gpio-diag-design.md)及其引用的 [TI SN74LVC1T45 §7.3.6](https://www.ti.com/lit/ds/symlink/sn74lvc1t45.pdf)。VCC 隔离条件是任一侧在地电位，未据此保证中间电压或瞬态无反灌。此次只驱动有电 A 侧逻辑输入。限原接线、没有附加电源和信号、随时能断主控电源，不能确认即停止。此次在线资料请求失败，依据既有器件审核和本地代码。
- [ELF](../logs/act02b/audit.txt) 证明 profile 1 的 dispatch 不含 GPIO1 W1TS 写入，持续巡检 GPIO1 低和 GPIO2 路由。B1 和 SERVO 的 authorized() 均返回 0。三个镜像均不链接真实喂食入口或标定写入接口。仅允许在人工明确接受换版复位后读回 ACT02A 镜像并核对分区，再写 0x10000 应用。复位会丢失旧 RAM 锁存，不能消除原故障结论。0x0 bootloader、0x9000 表、0xA000 NVS、0xF000 PHY 保留。禁止删除任何旧标记。
- 仅在 GO 后准备 GPIO2。S3 相机 LCD_CAM XCLK15 和 timer0/channel0 不变。LEDC LS timer1/channel1，XTAL、50 Hz、14 bit，1500 µs 对应 1229 计数，约 1500.244 µs。计数器暂停、复位和低位准备，hpoint=10240 为首个高段预留约 12.5 ms。先输入使能、下拉及输出路由检查，再 [MCPWM CAP0/1](../tools/actuator02/capture/main/capture.cpp) 布防并等待心跳。正常运行目标 100 ms，预期 5 对边沿。紧急停止不等脉冲结束。停止后四次 tick、至少 40 ms 再结束捕获，恢复下拉输入。捕获端检查 IE、输出路由、OE、保持位、输入选择恢复。80 MHz 名义 12.5 ns 每计数，硬件时间戳按 32 位模差。原始 e0…eN 是极性和捕获计数。预期 5 个高宽、4 个周期。±3 µs、±10 µs 是本版数字筛查范围，未作外部计量标定。最多 40 个边沿，结束时检查 500 ms 采集预算。超时、溢出、乱序、首末不低、脉冲数不符均不通过。ISR 丢事件及同源时钟误差仍需考虑。
- 屏幕结果 exchange 和 digital_samples_ok 都为 true 才表示本次主机记录与数字样点通过。供电、U3.A 电压、U3.B/U4.3 的 5 V 端以及真实动作均未验。断电时 LED3 意外亮、发热、复位、丢帧、无 STOP 回执均停止并保留记录。

## 关断与通信

切断时立即 W1TC、IN、OUT，发现高立即再次 W1TC，之后才取微秒时间戳和 CCOUNT。与 ACT02A 相比重写前不再插配置扫描。首读不被覆盖。短序列最多四对，见高再重写并提前退出。四次后续 tick 与持续巡检独立。首次时间戳在必要重写之后，不能与旧版的 first_us 直接比较。p0 非写入时刻。若需更精确的 PAD 下降沿，可预接空闲的硬件 CAP 输入捕获下降沿，但不能同时观测 CPU 两次写事务，两个时钟域也不直接对齐。本版未增设 GPIO1 捕获，不为测量延迟重写。

|输入证据|数字低态|锁存|
|---|---|---|
|CLEAN_LOW|完整且全低时确认|正常截止无故障|
|TRANSIENT_READBACK_HIGH|重写后低，后续四次稳定低且无反弹时为 LOW_AFTER_REWRITE|是|
|PERSISTENT_HIGH / REBOUND_HIGH|不确认|是|
|OUTPUT_LATCH_HIGH / CONFIG_FAULT|不确认|是|
|EVIDENCE_INCOMPLETE|不确认|板端异常锁存，主机证据不足保留已用标记|

所有结果保留记录、rail=UNKNOWN、next=0、需要人工审核。主机缺证不能反推板端已锁存。[ACT02A 实测离线回放](../logs/act02b/field.txt) 在完整交换条件下得到 LOW_AFTER_REWRITE，原判定及故障仍保留。未使用 0.645833 µs 作为阈值。

报文包含 boot 随机启动标识、reset 原因、time 启动微秒、sid 会话和 token 挑战。base/total/delta 为 ARM 基线、当前值和增量。五项依次为普通日志抑制、USB 控制写失败、控制发送/格式失败、命令解析或拒绝、心跳错误。诊断版让普通日志只计数，摄像头、双秤、温湿度和 OLED 任务保留，常规 USB 遥测与称重命令不会在本版输出。只比较本次控制完整性。主机检查计数回卷、大幅回退、启动变化、时间倒退、挑战和接收顺序，GO 短写保持 UNKNOWN，不重发。硬件接收不完整、无结果或无 STOP 不算通过。断联由 SOF 检查配合 130 ms 心跳租约、绝对期限和 CPU0 100 Hz tick。调度存在偏差，软件截止无硬件断路保证。

ACT02A 三次开口前后运行时间和命令计数重新开始，早期日志含启动片段，无法定位是用户复位、USB 枚举、驱动控制线、电源或看门狗。核对本机 pySerial 3.5 serialwin32.py 与 esptool USBJTAGSerialReset，串口打开后驱动才设置 DCB，关闭或枚举的瞬态不能排除。新包预设 DTR、RTS 均为 False，无主动切换。现场 pwm-test 一次打开完成状态、挑战、激励和 STOP，不需另开 status。esptool 换版本身仍会复位。

## 封存项与剩余证据

- [B1](../dist/act02b/B1-REVIEW-HOLD.zip) 只有 500 ms 空载目标，无 PWM 启动。U8.4/5 是两路电池分压，.6/.7 无网。VBAT_B、ENA_B、5V_SERVO 相互独立，ADC 没有实际 5 V 轨压回读。已有万用表可记录默认关闭和稳定残压，无法可靠证明短窗口内平台、尖峰、跌落与放电曲线。保留旧 501.558 ms 窗口和 LED3 观察作为历史信息。禁止延长、短接或绕过保护。后续需另审数字保护及独立 B 物理切断，借用具有合适量程与时间分辨率的记录仪或示波器记录 U4.2 对 U4.1 建立和撤销，复核电压、残压、实际舵机启动电流资料及受控负载下压降温升。需检查 U15、D5、L4 及 PH 路径。禁止以堵转验证。
- [SERVO](../dist/act02b/SERVO-REVIEW-HOLD.zip) 候选先低电平布防，允许后才使能供电，等待心跳及 60 ms 候选建立期，100 ms 运行目标，截止先关 EN 再停 PWM，停止后低位检查再还原下拉。60 ms 仅候选，须以动态电源数据复核。掉电时 PWM 可能仍有短尾及反灌风险。未确认供电能力、U4.3 真实波形及物理急停前禁止启用。仅预留 1480–1520 µs 单次标定，1500 µs 未认定停止，方向和实际旋转时间须实测。禁止 5 V 回接 GPIO。
- 两封存包无烧录入口，主机与板端双拒绝，不能靠改命令解锁。三个包各有 trial.csv。外部动作和电压不能由软件时长自动填写。

## 喂食及复现

[DEMO-01 只读页面](../dist/act02b/DEMO-01-ACT02B.html) 复用原样式，支持模拟回放和导入 bench summary.json。主机 [适配器](../tools/act02b/bridge.cpp) 链接正式 feeding::Controller，经 Dispense 提交并核算，内存台账只用于模拟。手动、计划到期、远程与 ROI 访问输入均为主机注入，无实板定时任务或联网。沿用 ACT01 稳定、超时、次数、关闭确认和异常中止，改用稳定碗增重作为主反馈，仅白色底板参与的仓减重作交叉检查及保守扣账。相差超过模拟门限 2 g、触碰、过期、无进展均停。宠物进食与落粮可能相互抵消，双秤不能独立排除所有偏差。无确认关闭及真实标定，不放行自动动作。历史日志按样本时间对齐回放，仅验证有效性门禁，H04-F 旧版本不代入 7/12。无真实出粮精度结论。

使用已有 ACT02A 暂存树和 host-act01 stubs，在项目根执行。仅首次重建环境时运行 init，init 中间镜像不用于部署。

```bash
source ~/esp/esp-idf/export.sh
bash tools/act02b/build.sh init
bash tools/act02b/build.sh 1 2 3
python -B tools/act02b/audit.py
bash tools/act02b/host.sh
python -B tools/act02b/field.py
python -B tools/act02b/pcb.py
python -B tools/act02b/package.py
python -B tools/act02b/acceptance.py
python -B tools/act02b/feed.py
node tools/act02b/panel_test.js
ctest --test-dir firmware/petfeeder/build/host-act01 --timeout 20
```

[测试输出](../logs/act02b/host.txt) 中 SIM 为寄存器替身，B1 和 SERVO 分别先验证封存，再仅在主机副本中测试内部路径。封存镜像未放行。package.log 的损坏镜像和 HOLD 异常是预期拒绝。重编译后必须重新核对摘要。
