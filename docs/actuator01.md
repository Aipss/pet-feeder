# ACTUATOR-01 · 现有 PCB 与上翻挡板

2026-12-27。**B1 HOLD，B2 BLOCKED。** 旧 CLIENT2 已用，不再运行。保持电池 B 和舵机物理隔离，保留当前主控供电、原故障锁存、标记及日志。不操作跳线、复位、烧录、清锁或重做标定。封存候选无放行命令。新建目录使用，原 DEMO-01 可继续独立演示。

## Windows 离线交付

在 PowerShell 从工作站下载。下列命令只下载、校验、解压和模拟，Python 3.10+ 仅用标准库。若目录已存在，换一个新目录，避免覆盖实验记录。

```powershell
Set-Location 'D:\Aipss\current\SmartPetHealthFeed\visual'
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory ACT01-offline | Out-Null
Set-Location .\ACT01-offline
$remote = 'wrk:/mnt/data/aipss/PetFeeder/dist/actuator01'
scp "$remote/PetFeeder-ACT01.zip" "$remote/PetFeeder-ACT01.zip.sha256" .
if ($LASTEXITCODE -ne 0) { throw 'download' }
$hash = ((Get-Content .\PetFeeder-ACT01.zip.sha256 -Raw).Trim() -split '\s+')[0]
if ((Get-FileHash .\PetFeeder-ACT01.zip -Algorithm SHA256).Hash -ne $hash) { throw 'SHA256' }
Expand-Archive .\PetFeeder-ACT01.zip .\lab
Set-Location .\lab
python -B bench.py verify
if ($LASTEXITCODE -ne 0) { throw 'manifest' }
python -B test_act.py
if ($LASTEXITCODE -ne 0) { throw 'tests' }
Start-Process .\SIM-report.html
python -B bench.py status
python -B bench.py demo
python -B bench.py demo --case failed-close --source REMOTE
python -B bench.py trial --us 1500 --ms 100 --observe
```

最后一条仅模拟单次脉宽，15 秒内人工逐字确认，其他输入一律中止。每次只有一个试验，台架模拟按墙钟运行，Ctrl+C 退出。无 COM、云端或真实运动选项。同目录另一窗口可用 python -B bench.py stop 中止待确认或运行中的模拟，等待输入时下一次回车生效。不会向实板发送 STOP。每次 demo 从独立的合成场景开始，冷却和去重在同一 Arbiter 实例内生效。runs 下按次保存原始 JSONL 和 CSV。双击 SIM-report.html 选择 14 个场景，拖动时间轴查看输入、状态、运动脉冲和稳定后判定值。SIM-results.csv、SIM-normal.csv、SIM-stages.csv 分别用于测试矩阵、绘图和流程截图。均为假设数据。

templates 内是空白实测表，复制后填写。calibration.json 仅保存待验配置，不会加载到硬件。unloaded.csv 记录方向、是否转动、停止、转数、惯性及重量，stop_mode 区分 POWERED_NEUTRAL、PWM_OFF 和 POWER_CUT。mechanical.csv 记录独立开闭。dispense.csv 填 5–10 行或更多，失败动作也要计入，action_success 用 0/1，保留唯一编号及 FIELD 标志。运行 `python -B bench.py stats 路径\dispense.csv` 得每次减重、增重、质量差、带符号误差、均值、平均及最大绝对误差、样本标准差、±2 g 比例和动作成功率。空表不出统计。不得将 SIM 填到 FIELD。

若需要另存封存包，在新目录执行以下命令。无需解压到演示目录，不含烧录入口。

```powershell
$remote = 'wrk:/mnt/data/aipss/PetFeeder/dist/actuator01'
$n = 'ACT01-REVIEW-HOLD.zip'
scp "$remote/$n" "$remote/$n.sha256" .
if ($LASTEXITCODE -ne 0) { throw 'download' }
if ((Get-FileHash $n -Algorithm SHA256).Hash -ne ((Get-Content "$n.sha256" -Raw).Trim() -split '\s+')[0]) { throw 'SHA256' }
```

## 只需补的静态证据

Final_1 网表及历史依据见 logs/gpio-offline.log、docs/r3-500-measurements.csv 和 docs/h05b1-gpio-diag-design.md。工作区仅找到 12 月 16 日版本，摘要与指定值相同。既有 8.01 V / 7.92 V 记录对应 B 有电，不能代替 B 断开的检查。无需重测旧电池电压、U7 分压和称重标定。

仅当 B 已物理隔离、U4 舵机线已拔离、主控与 USB/A 保持原有已知稳定组合、故障仍锁存且有安全接点时，记录一次静态值。记录 USB、A 实际状态，不为凑组合切换供电。以 U4.1 为板地，直流电压档，表笔在 COM 和 V 孔。不要用电流档跨接，不在带电板上量通断。夹具不安全、需碰细脚或供电组合不明就停，留空并注明原因。无安全测点不能据此推定为零。

|测点|B 断开后预期|必要性|
|---|---|---|
|U4.2 5V_SERVO|放电后接近 0 V，无再升高|必测，查 U3、U15 输出侧|
|C40.1 VBAT_B|放电后接近 0 V|必测，查转换器输入和测量支路|
|R3.2 GPIO1|持续 LOW，接近 0 V|必测，有安全接点可用同网 U6.3|
|R4.1 Q5 Gate|无约 8 V 上拉，预期趋近 0 V|必测，核对高阻节点偏置|
|Q5.3 ENA_B|不应持续带电，预期趋近 0 V，失电时逻辑未知|必测，U7 失电不能假设钳低|
|板侧 CN2.2 BAT_B_RAW|预期接近 0 V|已直接确认物理拔离时辅助，入口隔离不明时必查|

在 isolation.csv 记录仪表分辨率、精度、距拔离时间、首次与稳定读数。若放电后仍能分辨持续非零电压、回升、明显负压、异常发热、读数不稳或精度无法判断，立即停止后续步骤并保持隔离。无实测依据设定固定毫伏放行线。不要探测相邻裸焊盘，不以 GPIO 读低、LED 熄灭或万用表零值代替瞬态验收。

## 从静态到空载的三个关口

1. 审查以上静态值、模组型号及 GPIO1 附加支路。Q4 栅极与漏极的耦合、失电 U7/U15、U3 部分供电、U8/U9 经 H8 分压的回灌均需审核。参照项目中已有的 [U3 资料](https://www.ti.com/lit/ds/symlink/sn74lvc1t45.pdf) 和 [U15 资料](https://www.ti.com/lit/ds/symlink/tps5430.pdf)。静态通过后还需明确允许替换锁存现场、备份恢复、独立审核及单次新授权，才能考虑 B 断开、舵机断开的诊断。当前镜像拒绝授权。
2. 审核隔离诊断的首样本、重写、短序列、后续四点、STOP、时限及外设表现。任何瞬态高仍锁存。需另行解决 B1 有电时输出建立和撤销的电压、时间及安全判据，不能复用旧名额。B1 通过后才可审核 B2 舵机断开时的 U4.3 电平、频率、脉宽、首末脉冲、断联和关断。现有万用表不足以辨认微秒波形或瞬态跌落，需另获可信动态测量证据。没有要求另买开发板或电源。
3. 核实改装舵机的实际电压范围、启动及堵转电流资料，对照 B 路降压、走线、保护、连接器和电池能力，审查压降及温升。空载 LED3 无法证明带载。仅允许降压后的合规供电。不得用裸 2S、GPIO、3V3 或普通 USB 带舵机。获得独立空载放行后才由人在场固定机身，卸舵盘及挡板，无粮无宠物，保留随手可断的独立 B 电源。以中性候选附近单次小偏移开始，第一次就可能旋转。先测通电停止区间，再测两侧起转、方向、转数/时间、惯性及停止。停 PWM 可能继续转，STOP 无法保证物理失电。异常立即用独立物理断电手段终止，不重复。

## 候选实现与证据

- tools/actuator01/stage.py 在 firmware/petfeeder/build 下生成隔离源码树。R3、H04-F、摄像头时序、权重和既有包不改。保留 OLED、双路环境、HX711、USB 和 NVS 只读标定路径。两版沿用分区，均关闭联网与生产喂食。只读报告与历史版本的 writer_stack=0 表示写任务已移除。未验证栈余量、实际堆、供电和同负载下的丢帧。
- GPIO-DIAG 保留立即关断、首次 IN→OUT、原锁存和重写顺序。封存解码器不接受 arm、GO 和历史令牌。内部候选固定一次 100 ms，15 s 挑战，130 ms 心跳，CPU0 100 Hz tick，保留 2 s 冷却且不重授。主机替身直接测试 Guard。100 ms 比心跳租期短，不能用这次短窗口证明断联保护余量。IRAM tick 栈帧 192 B，短采样函数 64 B，静态块 88 B。首读和重写之前无新增采样。最多四对 CCOUNT/IN/OUT/CCOUNT，出现异常立即再写低并截断短序列。240 MHz，同核按 32 位模差除 240 得 µs，仅限短段，不是下降沿时间。普通任务经队列输出完成帧。日志解析用 `python -B bench.py diagnostic 文件` 或 `python -B bench.py replay GPIO-DIAG 文件`。
- 完整低记录归 IMMEDIATE_LOW。首高后转低为 TRANSIENT_READBACK_HIGH，全高为 PERSISTENT_HIGH，再次高为 REBOUND_HIGH。输出异常 OUTPUT_LATCH_HIGH、配置异常 CONFIG_FAULT、证据不足 SHUTDOWN_UNCONFIRMED。分类不解除故障，不证明轨压。正式 R3 判据未改。静态证据 logs/actuator01/audit.txt 和两份 asm。
- PWM-HOLD 的 release() 返回全拒绝。启动 EN 低、GPIO2 下拉输入。独立许可区分断开舵机的波形检查与空载标定。复用 H05-B 的整数 duty，50 Hz、14 bit、XTAL、timer1/channel1。相机保留 timer0/channel0，S3 的 LCD_CAM 产生 XCLK。名义每计数 1.220703125 µs，四舍五入半计数误差上限 0.610352 µs，1500 µs 为 1229，未计时钟误差。范围外直接拒绝，单次 60–300 ms 整帧，未标定仅在未来独立标定许可下允许候选 ±20 µs。零占空配置、暂停复位、12.5 ms 相位留白、60 ms 供电等待和首个有效心跳后才可启动。STOP/到期立即撤 EN，停 LEDC 置低，失败禁用输出靠 R20 下拉。紧急切断可能截断脉冲。通电中性需另测。板端有命令解析、独立 tick、USB 断联、递增心跳与 STOP。Windows 交付仅模拟、离线帧解析和表格，无实机传输器，后续现场版须另审连接、一次性授权与身份绑定。
- 最终 GPIO / PWM 应用分别 2,980,368 / 2,974,944 B，静态 DIRAM 159,523 / 139,951 B，IDF 报告剩余 182,237 / 201,809 B。PWM 队列和任务部分在运行时分配，静态差额不代表实测可用内存。IDF v5.5.4 实编、反汇编、分区、47 项 CTest、七分类和 STOP/断联、401 个 duty 输入、10 组运行终止路径及 Python 回归记录在 logs/actuator01。编译有既有 ESP-DL 未用变量告警。

## 挡板控制与报告

ROTARY_FLAP_GATE 使用连续旋转速度指令。水平轴、上铰接方向待实物核对。固定座须刚性支撑，舵盘连接防滑，运动全程无干涉，线束不拉称重结构，防夹、防落粮失控，留有手动安全隔离及接粮条件。不得用顶死找零。确认自重、摩擦、间隙、载荷、电压改变对开闭的影响。断电不能视作关门。没有可靠闭合证据或失电防漏措施时禁止无人值守真实喂食。

最少标定中性区及两侧起转点、开关方向、粗开与细开各自的脉宽和时间、各自回关时间、停转惯性、闭合漂移、断电位置、落粮尾量、稳定时间及各档单次出粮上界。先空仓独立开关，逐次确认关闭、查堵转和累积误差，再少量粮单次称量，在不同余量下重复，最后才做 20 g 闭环。位置传感器由 closed 输入预留，不新增 GPIO。每次启动 UNKNOWN，人工或传感器可确认初始关闭。计时结束仅 CLOSED_ESTIMATED；下一步需重新确认。出错或取消后停止并禁止自动重试，实物仍需检查开口。

**可直接用于报告的流程**　请求通过统一仲裁后，在挡板已确认关闭、双路称重有效且稳定时建立基线。按剩余目标和保守单次上界选择粗开或精补。独立计时打开、短暂保持、反向关闭，确认关闭后等待落粮与称重稳定。主反馈为粮仓初重减当前重量，辅助为碗当前重量减初重，两者之差用于查落粮异常。复核漂移和误差，在 ±2 g 内完成；余量不足以容纳下一次可能出粮时停止。卡粮、漏粮、超调、触碰、失联、超时或关门失败均终止。模拟正常场景历经两次粗开和一次细开，累计旋转 1020 ms，最终减重和增重均为 19.34 g，误差 −0.66 g。该记录仅验证算法，不计入真实精度或成功率。

client/feeding.py 的 Feed.request / step / snapshot 使用同一个 Arbiter。沿用 S12 的可信 UTC、冷却 30 分钟、每日 3 次与 60 g、目标 5–50 g、储备 5 g、双路新鲜度 750 ms、时差 250 ms，所有来源附加碗余量不超过 5 g 的保守条件。AUTO 消费 S05 确认的离开和进入，2 s 内有效，只消耗一次访问。模拟状态在进程内，不写生产 NVS。真实后端始终拒绝。上板前还需接回正式 feeding::Controller 和持久账本，验证故障恢复和每日额度。protocol.py 对接 DEMO-01-SENSE 快照，嵌套 act01 独立字段，不覆盖真实读数；原 Web 页面不改。未接 OneNET 或小程序。

模拟假设仅存在 simulation.py。20 ms 步长，开关死区各 20 ms，两方向全程分别 160/200 ms，流量按开度比例，落粮延迟 160 ms，振动恢复 180 ms，叠加合成噪声。仿真 closed 来自模型，实物无此证据。SIM-stages.csv 的 ms 是模拟时间轴，runtime_ms 只计正反运动，不含中性保持。方向与参数不得迁移到实物。

## 工作站复现

在项目根目录执行。两个构建与主机测试均会重新生成临时源码树，按顺序执行。

```bash
source /home/aipss/esp/esp-idf/export.sh
bash tools/actuator01/build.sh
bash tools/actuator01/host.sh
python -B tools/actuator01/audit.py
python -B tools/actuator01/client/test_act.py
python -B tools/actuator01/report.py
node tools/actuator01/test_report.js
python -B tools/actuator01/package.py
```
