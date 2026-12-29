# ACT02A 现场回传复核 · 2026-12-28

**烧录有成功证据。上传的三次 once 均在申请挑战之前被上位机拒绝。未获得本次关断采样。** 继续保持电池 B 与舵机拔离，B1 HOLD、B2 BLOCKED。勿使用旧版 once。

## 证据

原件保留在 logs/ACT02A，含私有备份，不随包分发。[22 项摘要](../logs/act02a-review/upload.sha256) · [原解析器复核](../logs/act02a-review/field.txt)。

- 16:54 目录的 partition.bin 和 previous.bin 与 R3 分区表和应用摘要分别一致。stage-2 记录在 0x10000 写入 2,980,736 字节并通过 esptool 校验。后续帧使用 ACT02-GPIO-DIAG 身份。两路称重遥测仍显示标定版本 7 和 12。未做完整 NVS 字节比对。遥测还出现过 hopper timeout=6780、bowl fault=13558 的累计值，末段有效帧中未见继续上升，需在未来带载前另查，与本次 GPIO 门禁无关。
- 五份 io.jsonl 各记录一次 12 字节 diag status，接收长度与对应 rx.log 一致。两份 summary.json 逐字段一致。三份 failure.json 的 not pristine, keep latch 来自原 Session.run 在 reserve 之前的判定。旧版通用错误名 SHUTDOWN_UNCONFIRMED 在这里不能用来判断实际关断失败。
- 五帧均为 off/idle，GPIO1 输入和锁存均低，GPIO2 下拉输入，config_ok=1，fault=0，id=0，samples=0，start_us=off_us=0。板端 cmds 为 1、2、3、5、6，rx 为 12、24、36、60、72。第 4 条相差 12 字节，无独立原文，不能补写。该长度不足以构成 ARM，之后同一时间序列仍无挑战号或关断记录。无证据显示已发生 GPIO1 激励。
- tx_fail 与 log_drop 每帧相等，分别为 25754、25813、25873、26277、26335。lost、trunc、malformed、invalid、missing 均为零。固件 usb_r2.cpp 的 transmit 在普通日志写失败时同时增加 failures 和 log_drop，控制写失败另记 lost 或 truncated。旧工具 loss() 将开机累计 failures 非零直接用于拒绝。计数符合后台日志写失败，无法由上传记录确定每次失败的物理原因。

## 同一项隔离诊断的客户端修正

[操作手册](../tools/actuator02/client2/README.md) · [新客户端](../dist/windows_flash/PetFeeder-ACT02A-GPIO-CLIENT2.zip) · [摘要](../dist/windows_flash/PetFeeder-ACT02A-GPIO-CLIENT2.zip.sha256)

保留 ACT02A 固件、旧工具目录、板卡身份、安装收据、两处旧授权和所有故障证据。此包不含烧录或复位入口。仅限原单次许可未消耗且现场仍满足原隔离条件。若存在 ACT02-DIAG.used 则停止。先 status，只有明确显示两次稳定空闲才单独调用 once。任何异常不重复。

会话内以首个状态为计数基线，两次状态间隔约 250 ms，检查接收字节及命令递增。仅允许 tx_fail 与 log_drop 相等，绝对控制丢失、截断等为零，且各帧两个累计量无变化。人工授权后再取一次 armed 状态，核对挑战号与计数，变化时拒绝 GO 并尝试 ETX。保留故障锁存及板端 100 ms 期限。原板端分类仍使用累计 failures，可能出现 class=SHUTDOWN_UNCONFIRMED。observed_sequence 只描述原始样点，不能改写板端判定。窗口异常或缺 STOP 回执不算完整交换。禁止据此解锁带电实验。

[虚拟串口](../logs/act02a-review/pty.txt) 用固件原收发路径和假寄存器注入普通日志写失败，复核状态、独立 STOP、取消、全低及首高后低。新包 [解包验证](../logs/act02a-review/package.txt) 覆盖五份现场回放、九项离线测试与篡改拒绝。SIM 文件为合成证据。新客户端尚未在 Windows 与真实板卡联调。
