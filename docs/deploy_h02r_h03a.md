# Deploy Board Final · H02R 与 H03-A

软件构建与主机测试通过。B 版实机采集已完成。用户已完成焊接及外设连接，此前记录 H6 断开、H7/H8 接通，操作前复核。ESP32 通过 USB 连接 Windows，Linux 保持 ESP-IDF v5.5.4。

## PCB 网络与固件

核对 `reference/hardware/ProDoc_Deploy-Borad_2026-12-16_Final_1.epro2` 内的 EPRU 原理图和 PCB `PAD_NET`。最终工程的 H6 两端为 5V_BRD/5V_LOGIC，H7/H8 分别接 VBAT_A/VBAT_B 支路。

| 资源 | 最终 PCB |
|---|---|
| SSD1309 | I2C0 100 kHz，GPIO41 SDA、GPIO42 SCL，经 U11 隔离，由 PER_READY 控制 |
| 房间 SHT40 模块 TX | U11 UART_TX_ROOM → GPIO38，UART1 RX |
| 粮仓 SHT40 模块 TX | U11 UART_TX_TANK → GPIO39，UART2 RX |
| 粮仓 HX711 | U12 DT GPIO40、SCK GPIO21，仅 E 开放原始采样 |
| 食盆 HX711 | U12 DT GPIO47、SCK GPIO14，仅 E 开放原始采样 |
| 舵机 | GPIO2 PWM，GPIO1 SERVO_EN。U6 的 GPIO1_BRD 连接 Q4 栅极，R3 下拉，GPIO48_BRD 无此连接 |
| ADS1115 | U8 ADDR 接 GND，I2C0 0x48。AIN0 接 BAT_A_ADC，AIN1 接 BAT_B_ADC，AIN2/AIN3 未接，ALERT/RDY 未接。U9 切换分压信号 |
| PER_READY | R11 拉至 3V3_BRD，接 U1 外设电源控制及 U11/U12 开关使能，无 ESP32 反馈脚 |

Deploy profile 禁用内部 ADC，GPIO1 无 ADC 初始化。ADS1115 只登记资源。E 仅开放 HX711 原始采样。舵机、出粮、自动和远程喂食均受原有锁保护。GPIO1 和 GPIO2 由硬件在复位及默认状态下管理，应用不驱动它们。I2C 及 Probe 先等待 500 ms，再通过总线应答与 RX 数据观察外设状态。OLED 掉线后释放显示设备句柄并每 3 秒有界重试，恢复时重新初始化。UART 在整个采集窗口保持监听，外设重新输出后继续记录。

## 电源与首次启动

首次选 B。先确认舵机驱动电源物理断开，断电复核跳线和共地。USB 接入期间保持 H6 开路，禁止将外部 5V_LOGIC 与 USB 供电的 5V_BRD 并联。只有 USB 供电已移除且确认单一合规电源、极性和电压，或已核实独立防反灌设计后才考虑闭合。USB 单供电且 H6 开路时不能假定 5V_LOGIC、U14 的 3V3_PER 已建立。外设供电不明时暂停 B 实测。检查复位、下载、运行期间 GPIO1 低、5V_SERVO 无输出，GPIO2 无 PWM。未完成电测前沿用 R3 100 kΩ 下拉，GPIO48 不配置。Q4/Q5 经 ENA_B 与 U7 监控共同约束 U15，GPIO2 经 R12、U3 转换。

[焊盘证据](../logs/deploy-nets.log)与本轮表一致。历史 V1.4 的 GPIO1 ADC、GPIO48 EN 不适用。H7/H8 后分别经 R8/R21 100 kΩ 和 R10/R23 33 kΩ 分压，C4/C17 100 nF 对地，再经 R9/R22 1 kΩ 接 U9。两路开关控制接 3V3_BRD。H04A 可在现有 I2C0 所有者中单独限时 probe 0x48，与 OLED 0x3C 分开判定，不重复建总线。本轮无采样或百分比。OLED 保留 1024 B 中文双栏及无效占位，单轮有限探测，Deploy 持续每 3 秒重试，未读 PER_READY。

## 构建与回滚

|版本（均有视觉、USB 文本）|build 目录|应用 B|静态 DIRAM B|
|---|---|---:|---:|
|A 外围关闭，回滚用|deploy-A|2900976|123635|
|B OLED 与双 RX，离线|deploy-B|2926112|127671|
|C B 加 Wi-Fi、SNTP、OneNET|deploy-C|3605776|187991|

C 比 H02 C 静态增加 4004 B。B/C 共用一个 3072 B 任务栈，每路请求 RX 1024 B、TX 0、无事件队列。驱动额外开销、TLS 峰值、各任务栈余量待测。Token 于北京时间 2026-12-10 05:54:03 到期。C 联网前在根目录本地交互运行 `python3 tools/onenet/configure_token.py --days 7`，重新构建打包 C。不得公开固件或日志。

```bash
source ~/esp/esp-idf/export.sh
for p in A B C; do
  (cd firmware/petfeeder && bash build_deploy.sh "$p") || break
  python3 tools/deploy/package.py firmware/petfeeder/build/deploy-$p dist/windows_flash/$p.zip || break
done
python3 tools/deploy/check.py
```

Windows ESP-IDF PowerShell 使用 esptool 4.14.0。先确认目标 ESP32-S3 身份、原固件和分区可恢复、串口独占。用新目录，替换主机和端口。脚本按构建参数写三镜像，保留 NVS。回滚外围时改为 A 重新执行至 flash 步骤。A 不恢复用户旧固件。

```powershell
$Ssh = 'aipss@LINUX_HOST'
$Root = '/mnt/data/aipss/PetFeeder'
$Port = 'COM7'
$P = 'B'
scp "${Ssh}:${Root}/dist/windows_flash/$P.zip" .
if ($LASTEXITCODE) { throw 'Download failed' }
Expand-Archive ".\$P.zip" ".\deploy-$P"
Set-Location ".\deploy-$P"
.\flash.ps1 -Port $Port -Profile $P
.\capture.ps1 -Port $Port
Select-String -Path .\h03a.log -Pattern 'sht40_probe|SSD1309|stack_min'
scp .\h03a.log "${Ssh}:${Root}/logs/h03a-B.log"
```

烧录成功后等 COM 重新出现。采集提示出现时按一次 EN，保持 150 秒。若复位导致 USB 断开，脚本会重连同一端口，勿反复复位。若 COM 编号变化，确认设备后使用新编号重开。若 h03a.log 已存在，脚本会警告并另存，查看和上传命令中的文件名请改用 Saved 显示的实际路径。检查 room/tank 两路帧及 complete、OLED 显示和视觉。每路最多 8192 B，共 120 秒。CR 或 LF 分帧，忽略空行，end 为首个结束字节，HEX 为原始载荷，ASCII 非打印字节替换为点。dt_ms 为读取时差，首帧 -1。超过 128 B 丢到分隔符，静默 3 秒清残帧，每路每 250 ms 最多输出一帧。统计软件帧溢出，不覆盖硬件 FIFO 丢失。温湿度未解析。已取得真实日志，脚本重连分支及电气验收待核。

## 2026-12-20 B 版实测

[日志](../logs/h03a-B.log) ELF 前缀 749369d6f。两路各 120 帧、2160 B，16 B 载荷，首分隔符 CR。统计错误、超时、溢出、限频、残帧均为零。[统计及主机回放](../logs/h03a-B-summary.txt) 240 帧通过现有解析器。SSD1309 0x3C ready，视觉至 frame=300。IDF 内部上拉关闭触发提示，PCB R15/R24 为 4.7 kΩ。未验证实际屏幕、电气、掉电恢复及 D 版任务。
