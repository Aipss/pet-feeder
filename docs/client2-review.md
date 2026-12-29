# R3 首次授权中止记录与 CLIENT2 放行审核 · 2026-12-25

## 现场记录

来源为用户陈述及 Windows 本地助手的复核摘要。工作站未找到 12 月 25 日原始文件，未直接审阅或计算其摘要。Windows 原件保留于 `D:\Aipss\current\SmartPetHealthFeed\visual\H05-B1-PWR-R3-500MS-ONCE\logs\`，首次尝试文件名为 `H05-B1-PWR-R3-20261225-172946-075794.log` 与同名 JSON。旧目录 B1-500.used 保留，旧包不得再用。

用户确认首次放行包 VerifyOnly 通过，R3 真实版已烧录，COM17 正常。17:26:08 和 17:27:22 均为 off，fault、pending、GPIO1、请求、锁存、输入、lost、write_timeouts 均为 0，GPIO2=input/0、gpio2_mode=input_pd、config_ok=1、inhibit=False。OLED 实屏与双 HX711 正常。MG996R 断开，电池 B 可独立切断。VBAT_B、Q5 Gate 约 8 V，默认 LED3 熄灭。GPIO1 与 ENA_B 的“未观测到”缺少数值，5V_SERVO 静态读数亦缺。三者待确认，不能沿用换版前的零值。

|主机单调时间 s|摘要事件|
|---|---|
|441283.953 → 441283.984|status → off|
|441283.984 → 441284.000|on 500 → challenge 3317057534，armed|
|441293.734 → 441293.750|STOP → off，manual_stop|
|441293.750 → 441293.781|status → off|
|441293.843 → 441293.875|status → off，pending=0|

用户确认实际粘贴 `" GO 3317057534"`，首字符为 ASCII 空格。旧 b1.py 原样返回，r2_transport.py 的 manual 要求逐字符相等，跳过 GO 仍进入 cleanup。check_once 因没有结果而报通用错误。challenge 到 STOP 为 9.734 s，未达 15 s。摘要无 GO、无 enabled，start_us、off_us、beats、valid、GPIO1、high_read、fault、write_timeouts 全为 0，low_read=1，immediate_low，inhibit=False，completed=False。结合用户确认和模拟复现，首次授权输入不匹配根因确认。软件证据显示未发送 GO、未发生真实使能、未见固件故障。LED3 未亮与此相符。此次不能评价板上器件、动态建立、关断或 R2 首读异常。

## 决策与变更

仅据此次明确的未发送记录和人工重新审核，允许使用独立 CLIENT2 目录，在默认电压和现场边界复核后新申请一次空载 500 ms。B1 HOLD，B2 BLOCKED。CLIENT2 是 Windows 客户端修订，无固件、烧录入口或重试选项。保留原目录、标记和日志。新标记只约束本目录，操作流程禁止通过复制目录、直接运行内部依赖或重解压绕过。

新 b1.py 仅对两次交互返回值 strip(" \t") 所代表的普通空格与水平 Tab 做首尾清理，仍以原始十进制字符串逐字匹配。内部空格、大小写、数字内容及 Unicode 均不转换。人工输入首命令完全匹配后独占创建标记，再查询和申请。原客户端二次核对令牌、发心跳、STOP 和最终查询。主机从申请写入前保守计时，在等待输入返回后和 GO 写入前检查 15 s，键盘等待本身不强制中断。板端期限独立生效。无自动确认。原始键盘文本不额外写入日志，协议帧仍包含通信令牌。

旧入口在输入错误后只报通用中止。新入口分别记录 input_status、go、enabled_frame、end_frame、shutdown、uncertain、outcome。GO_WRITE_UNCERTAIN 表示写入中断或短写，GO_SENT_BUT_UNCONFIRMED 表示主机写完未确认，ENABLE_CONFIRMED 仅指同一挑战的 enabled 帧。缺失 end 或 STOP 回执不能判完成。SOFTWARE_OFF_REPORTED 只代表软件回执和后续低状态。rail 始终 unknown。任何不确定性均禁止重试。

## 完整性与验证

旧 ONCE ZIP 为 faf6e022435015789ceddc527474952582256b0a02038da8193994bc38ae4969。真实版 ELF 为 2990a0649245a2395be67f5f8df83472cd1cbfd7d868993a5692285c03d41350。打包核对既有 ELF，逐字节比较原封存 ZIP、ONCE 和构建目录三段 BIN。manifest 的 reference_images 仅作追溯。client/power.py 和 client/r2_transport.py 直接复用原字节并固定 SHA256。启动校验清单及依赖摘要。没有修改 ESP32、NVS 或 H04。GPIO1 默认低、GPIO2 下拉输入、CPU0 100 Hz、130 ms 租期、1980 ms 上限、至少 2 s 冷却、首次故障锁存和先写低再采样保持原状。

离线 31 例包括旧版复现、新版输入、模拟 500 ms、异常和标记。既有放行测试 9 项、R3 主机 26 项及 PTY 故障回归通过。包内 tests.txt 和 changes.diff 记录结果与入口差异。模拟不能验证 Windows CDC、实板电压或物理关断。CLIENT2 未在 Windows 实跑。
