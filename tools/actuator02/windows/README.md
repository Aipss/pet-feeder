# ACT02-GPIO-DIAG · Windows 单次隔离诊断

**仅放行同一块 PetFeeder 在电池 B 和 MG996R 全程物理拔离时，人工发起一次 GPIO1 数字诊断。** BATTERY_B_STATIC_ISOLATION PASS 限于 2026-12-27 用户报告的五项 0 V。仪表型号、分辨率和断电时长未知。B1 动态电源 HOLD，B2、PWM、真实运动及喂食不放行。

## 每步确认

- 同一块 ESP32-S3-CAM、PCB、跳线、USB 和主控逻辑供电。确认电池 B 插头及舵机线已拔离，U4 空，移走表笔、无外部信号或其他供电接入 B 侧。保持独立物理断电能力。有人全程监督，无粮无宠物。若装配变化、无法确认隔离或异常发热，停在此处。
- 保留旧版目录、B1-500.used、12 月 26 日原始故障日志，不运行旧工具。关闭 DEMO-01、monitor 和其他 COM17 占用程序。在 ESP-IDF PowerShell 的可写新目录解压，使用 Python 3.10+、pySerial 3.x、esptool 4/5。
- **读回备份时就可能复位。** 原 R3 的 RAM 锁存会随复位丢失。仅在已保留原始故障证据并接受换版复位后才执行 Flash。新版本显示 fault=0 只代表新一轮启动。
- 本包没有 PWM、舵机或喂食命令。GPIO1 与实际 EN 同网，软件无法识别电池是否插入。整个测试后保持 B 与舵机断开，不把诊断镜像留作带电运行版本。

## 1　离线核验

```powershell
.\flash.ps1 -VerifyOnly
python -B test_offline.py
python -B deploy.py review isolation.csv
python -B deploy.py parse example-sim.log
```

默认不带参数的 flash.ps1 和 deploy.py 均只校验文件。示例是合成寄存器、虚拟串口日志，包含故意构造的回卷与故障。示例输出不能当作实物数据。PowerShell 脚本策略受限时可用 python -B deploy.py verify。任一步失败均停止。

## 2　只烧录应用

```powershell
.\flash.ps1 -Flash
```

按提示逐字输入 `B-OUT SERVO-OUT` 和 `RESET R3 FLASH ACT02`。等价 Python 入口为 `python -B deploy.py flash`，二选一，不重复执行。工具核对 COM17、USB VID/PID、历史板卡序列号摘要，读回核对分区与 R3 应用并备份到本次 logs 目录。三个 esptool 阶段可能分别复位，阶段间重新检查身份。任一读回不符则不写。历史布局 bootloader 0x0、partition table 0x9000、NVS 0xA000/20 KiB、factory 0x10000/8000 KiB。随包保留 bootloader.bin 和 partition-table.bin 供核验。只写 0x10000 的 gpio-diag.bin，不全擦、不覆盖 NVS，不自动激励。失败请保留现场与日志，不自动恢复或重试。

## 3　检查状态

待重新枚举为 COM17，启动稳定后执行

```powershell
python -B deploy.py status
```

按提示核对隔离，输入 `B-OUT SERVO-OUT`。只有显示 PRISTINE OFF，且 state=off、fault=0、GPIO1=0、OUT=0、GPIO2=input_pd、config_ok=1，板上无异常，才进入下一步。遇到其他状态先停。不要因等待而重新烧录。

## 4　唯一一次人工激励

```powershell
python -B deploy.py once
```

确认物理隔离后输入 `B-OUT SERVO-OUT`。二次预检通过后，按屏幕实际随机数输入 `ISOLATED 数字`，空格及大小写必须匹配。客户端限制 14 s，板端挑战 15 s。仅一次 100 ms 软件目标，无时长选项，无自动重试。CPU0 100 Hz 独立 tick 与 RX 都检查期限，实际时长可能超过软件目标，130 ms 心跳租约不延长期限。任意结果、超时、输错或中断后停止。申请挑战前即写一次性标记。

- 当前窗口占用串口时按 **Ctrl+C**，客户端尝试立即发 ETX STOP。若程序未占用串口，可独立执行 `python -B deploy.py stop`。不要在 COM17 已被占用时开第二个连接。STOP 不等同物理断电。首次实验前调用 STOP 也会形成关断证据，不能再授权。
- 结束后保持隔离。若需复查，只用 `python -B deploy.py status`。禁止再执行 once、重启清锁、删除标记或连接电池 B。
- 若有 LED3 意外点亮、异味、异常发热、复位、断联、身份不符、GPIO2 unsafe、读回高、丢帧、配置异常、故障或无最终回执，立即停止。出现电气异常优先安全物理断电，保留证据。

## 5　结果

每个操作打印日志路径。logs/时间戳/ 下有 rx.log、io.jsonl、summary.json、summary.txt，含完整短序列时另有 summary.csv。异常流程可能只有原始记录及 failure.json。离线重解析可用 `python -B deploy.py parse .\logs\实际目录\rx.log`。保留整个现场日志目录及 %LOCALAPPDATA%\PetFeeder\ACT02-GPIO-DIAG 下独立标记，备份文件仅本地保存。

表格 first 为首次 IN/OUT 与原有读取后时间戳。first_config_ok 是首次关断路径中的配置谓词，包含输出路由、输入使能、OE、保持和 GPIO2 下拉输入等检查，RTC 时钟门控时 RTC 分支可见性有限。完整帧中的 mux、route 是该帧的快照。p0–p3 在必要重写后开始，以 p0 的起始周期为零，按同核 240 MHz、无符号 32 位差换算。t1–t4 是后续 tick 的板端微秒值。两个时基不拼接。第一个已观察 LOW 不能换算为实际模拟下降沿，不能区分自然回落与重写贡献。

IMMEDIATE_LOW 为采样均低；TRANSIENT_READBACK_HIGH 表示首高后观察到低，仍锁存。PERSISTENT_HIGH 表示持续观测高，REBOUND_HIGH 表示低后再高。OUTPUT_LATCH_HIGH、CONFIG_FAULT、SHUTDOWN_UNCONFIRMED 分别表示输出锁存高、配置异常和证据不足。异常时程序以非零状态退出是保护行为。即使全低，也只获得本次隔离条件下的数字证据。
