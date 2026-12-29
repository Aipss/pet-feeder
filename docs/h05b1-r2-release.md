# H05-B1-PWR-R2 人工 B1 电源测试放行单

**2026-12-23 00:20 起暂停放行。** [首次 500 ms 实测](../logs/r2-field-002012.txt) 关断时锁存 gpio_readback_fault。独立切断执行器供电，MG996R 保持断开。禁止复位清锁重试或继续 1000/2000 ms。以下部署及授权步骤仅作历史记录，重新审核前不得执行。保持 PCB 供电跳线，不输出 PWM，不进入 B2，不投喂。

## 异常时先独立切断执行器供电

任何 USB 写入超时、心跳缺失或失联、异常复位、读回或电压异常、缺少关断证据，立即用独立物理手段切断执行器供电，停止后续测试。不要等 USB 回执、软件定时器或重新连接。不要把拔掉 ESP32 的 USB 当作执行器断电。

- 正在等待 GO 或运行窗口时，可按一次 **Ctrl+C** 让客户端尽力发送一次 off。此时没有第二个命令提示符，不另开 COM17。
- 若已处于客户端首个提示符，输入 `servo power off`。若客户端已退出，在物理隔离且串口空闲后重新运行 `python .\power.py --port COM17 --manual`，输入同一条命令。无需 GO。
- 关闭串口、写成功、LED 熄灭、收到 off 或 GPIO1 低均不能单独证明轨压安全。确认实际电压和衰减，保留故障记录，不重新授权。

## 部署前与烧录

1. MG996R 整体物理断开，U4 不带负载。部署时执行器电源支路保持物理隔离。沿用已经核准的供电、接地和防反灌方案，不改跳线。确认独立断电手段可用。没有测量条件、端口身份不明或原固件不可恢复时停在此处。
2. 保留原包及 DRY 回滚包。关闭 monitor、capture.ps1、weight.py 和其他串口程序。在 Windows ESP-IDF PowerShell 进入存放 ZIP 的目录，执行以下校验。逐步核对，每步出错立即停止。确认 COM17 对应本板原生 USB Serial/JTAG，状态正常、端口独占。

```powershell
Get-PnpDevice -PresentOnly -Class Ports | Where-Object FriendlyName -Match '\(COM17\)' | Format-List Status,FriendlyName,InstanceId
$zip = '.\H05-B1-PWR-R2.zip'
$expected = '5d8a66db41aff94c20b20240c7638162094169f0d118b6e8193e1dca0be5fbdc'
$actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
if ($actual -ine $expected) { throw 'ZIP SHA256 mismatch' }
$actual
```

3. 只在摘要匹配后解到新目录。真实包名无 DRY 后缀。脚本检查 SHA256SUMS、profile、目标、镜像大小及地址。不要用 erase-flash。

```powershell
Expand-Archive -LiteralPath $zip -DestinationPath .\H05-B1-PWR-R2 -ErrorAction Stop
Set-Location .\H05-B1-PWR-R2 -ErrorAction Stop
Get-Location
.\flash.ps1 -Profile H05-B1-PWR-R2 -Port COM17
```

## 先检查默认状态

等待启动稳定并再次确认 COM17。在解压目录启动客户端。每次运行仅处理一条人工命令。

```powershell
python .\power.py --port COM17 --manual
```

在 Python 提示符输入 `servo power status`。检查终端状态及本次 .log 中的 `@R2 H05-B1-PWR-R2 status`，应为 `state=off GPIO1=0 GPIO2=input/0 fault=0`、`low_read=1`。首次正常启动未试验时通常为 `reason=idle`。真实版没有 DRY 后缀。任何异常均停止。

在现有已核准的 B1 空载供电条件下，先用仪器核对默认 GPIO1 低、ENA_B 低、5V_SERVO 接近 0 V、GPIO2 无 PWM。上游无电时测到 0 V 无法验证关断功能。只有现场能安全提供独立可切断的既定支路供电，且保持 MG996R 断开，才可继续。按 [板级电路记录](h05b.md)，GPIO1 通过 Q4/Q5 控制 ENA_B，U7 也能钳制 ENA_B。依据 [TI TPS5430 数据手册第 3 页](https://www.ti.com/lit/ds/symlink/tps5430.pdf#page=3)，在有效输入条件下，ENA 低于 0.5 V 停止开关，高于 1.3 V 可启动。不得强拉 ENA_B 或绕过保护。预先设置波形采集，记录上电和复位瞬态。软件没有轨压反馈。

## 一次一档，逐档复核

每一档都重新运行同一个 PowerShell 启动命令 `python .\power.py --port COM17 --manual`。在客户端首个提示符只输入该档完整命令。禁止循环、粘贴多条、管道预填或自动重试。

| 顺序 | 客户端输入 | 软件截止点 | 放行前提 |
|---|---|---:|---|
| 1 | `servo power on 500` | 500 ms | 默认状态和仪器已确认 |
| 2 | `servo power on 1000` | 1000 ms | 第一档波形及日志已人工复核 |
| 3 | `servo power on 2000` | 1980 ms | 第二档波形及日志已人工复核 |

客户端先自动查询 off，再向板端申请一次授权。出现提示后，确认断开舵机且仪器就绪，在板端授权的 15 秒内逐字手输本次提示的 `GO 数字令牌`，GO 大写，中间一个空格。不要输入占位文字、复用令牌或手动发心跳。未准备好就取消。授权有效期由板端执行，即使提示仍在也可能已过期。

每档结束后先检查以下证据，确认电源轨恢复且至少冷却 2 秒，方可决定是否人工进入下一档。

- 在 .log 中核对同一试验 ID 的 challenge → enabled → end → off。challenge 应 armed 且 GPIO1=0，enabled 应 on 且 GPIO1=1，end 应 off、reason=deadline、high_read=1、low_read=1、GPIO1=0、fault=0，GPIO2 全程 input/0。清理 off 应保留原始关断原因。任何缺帧、混行或异常均停止。
- 检查写超时为 0、无 ABORT、无丢拍和非法拍，核对实际 TX 序号与板端 valid、seq、missing、invalid。人工模式不会自动判定所有缺号，单看 completed=true 不够。板端接受严格递增序号，向前跳号会累计 missing。90 ms 为此前通信性能目标，130 ms 为心跳保护阈值。
- 记录 (off_us − start_us)/1000 得到板端软件窗口毫秒数。100 Hz 检查存在采样和调度延迟。2000 ms 请求按 1980 ms 设置截止点，不能保证物理电压精确持续 1980 ms 或 2000 ms。以示波器等能够捕获短脉冲的仪器记录 GPIO1、ENA_B、5V_SERVO 开启、峰值、稳定约 5 V、关断和衰减，记录 GPIO2 无 PWM。保留原始波形和时间基准，确认关断后回到默认状态。软件不能保证 CPU 完全停顿、复位瞬态或硬件故障时的关断。

## 日志位置

文件保存在启动 Python 的当前工作目录，按以上步骤即解压目录。每次独立产生 `H05-B1-PWR-R2-YYYYMMDD-HHMMSS-ffffff.log` 和同名 `.json`。用以下命令定位。

```powershell
Get-Location
Get-ChildItem -File -Filter 'H05-B1-PWR-R2-*' | Sort-Object LastWriteTime -Descending | Select-Object FullName,Length
```

status 和单独 off 的 JSON 可能是空 results，取消授权也可能 completed=true。以 .log、实际测量和操作记录交叉核对。四次正常操作应分别留存状态及三档的原始文件。异常时只保留已执行部分，记录停止原因，禁止为补全日志继续测试。

## 审核依据和放行范围

- [正常通信](../logs/r2-field-234823.txt) A/B/C PASS。COM17 full 三轮、low 一轮各 60 秒，5996/5996 有效，写超时、心跳超时、缺号均为 0，最大板端接收间隔 62.994 ms。R1 周期性写超时未复现，唯一根因未确定。用户确认 H04 正常运行及 DRY 期间 GPIO1 低、GPIO2 安全输入，日志中可见的读回与此一致。
- [故障注入](../logs/r2-field-000228.txt) D/E/G/H/I 七例 PASS。主动停止心跳、STOP、错误令牌、重复序号、迟到、队列积压和 TX 任务暂停 250 ms 均符合预期。H/I 各 29/29 拍，丢弃 2 个 full 和 5 个 status，结束回执完整。板端普通日志发送失败计数在首次查询、正常套件开始、正常套件结束、故障套件开始和结束分别为 52、84、84、1561、1561。两套件运行期间均未增加。low 另主动抑制 151 条日志。未验证 Windows CDC 真实卡死。F 物理 USB 断开重连 BLOCKED，延期至 ESP32 独立供电阶段，不为此改跳线或在真实电源窗口拔线。
- [封存产物核查](../logs/r2-b1-release.log) 与 [SHA256](../logs/r2.sha256)。历史 11 个 ZIP（含 R1 客户端）和当前两包均匹配。真实版 ELF 以 9a1ccf4627ab 开头，包内应用描述符与 ELF SHA256 一致。两包仅 bootloader.bin、petfeeder.bin、manifest.json、SHA256SUMS 不同。引导镜像差异仅为编译时间、校验字节和尾部摘要。power.py、flash.ps1、分区表均相同。esp32s3、DIO、80 MHz、16 MB，镜像地址为 0x0、0x9000、0x10000。分区表解码显示 NVS 为 0xA000 起 20 KiB。烧录范围不覆盖 NVS，无全擦除。正常 B1 路径不写标定，原 H04 手工写入功能仍在，本次禁止使用。
- firmware/petfeeder 两版均 PF_POWER_ONLY=ON，PF_H05_A/B=OFF。统一路径后 1057 条编译命令相同，sdkconfig 仅 CONFIG_PF_R2_DRY 不同。servo 组件只编入 usb_r2.cpp。DRY 模拟状态、quiet 和 stall 注入仅在 DRY 生效。真实版独有 15 秒一次性 GO、使能、1980 ms 限幅和关断后至少 2 秒冷却。两版共用 usb_protocol.hpp 的分帧和令牌、序号解析，命令前缀分别为 usb bench 和 servo power。power_control.hpp 的 Guard 共用租约、截止检查、首因保留和 GPIO/内部故障锁存。普通心跳超时触发关断，不等同于硬件故障锁存。心跳只能续租，不能推迟绝对截止点。
- 两版各一个安装、读取、写入调用点。RX 6/CPU0，TX 5 未指定核。真实版 app_main 首调 initialize，先 W1TC 清 GPIO1 再配置输入输出，GPIO2 配置下拉输入。运行时核查 GPIO2 复用、输入使能、输出禁止和低电平，未持续核查下拉位。复位到应用初始化之间仍需电测。真实版 bench 有一处置位寄存器引用，DRY 为零。ELF 未见 LEDC、MCPWM、旧舵机或投喂执行入口。CPU0 100 Hz 独立 tick 位于 IRAM 0x4037bb20，直接清零和读回，临界区不写 USB，无需 TX 任务或主机确认。USB 连接状态由 RX 另查。原审核未执行 Windows 烧录或实机电测，后续回传触发暂停放行。
