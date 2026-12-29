# ACT02A CLIENT2 · 仅更新 Windows 收集工具

只配合已安装 ACT02-GPIO-DIAG 的同一块板使用。保留原目录、Windows 用户、安装收据及全部标记。不重新烧录、不主动复位、无清锁命令。B1 HOLD、B2 BLOCKED。此包无固件。默认离线校验。

现场仍需 B 电池和 MG996R 全程物理拔离，U4 空，无探针、额外供电或跳线变化，USB 和逻辑侧保持原状。有人监督，可立即安全物理断电。关闭串口监视器等占用 COM17 的应用。无法满足时停止。

1. 新目录解压后，在 ESP-IDF PowerShell 执行 `python -B client.py verify` 与 `python -B test_offline.py`。示例日志均由虚拟串口生成。
2. 单独执行 `python -B client.py status`，按提示输入 `B-OUT SERVO-OUT`。只读两次，间隔约 250 ms。必须显示 PRISTINE OFF / TWO STATUS FRAMES STABLE / NO ARM / NO GO，且无电气异常。如有标记、锁存、身份不符、丢帧或其他错误，停止并保留 logs。
3. 确认条件仍满足才单独执行 `python -B client.py once`。按提示输入 `B-OUT SERVO-OUT`。两次预检通过才保留一次性名额并发送 ARM。14 秒内输入 `ISOLATED 数字`（数字取屏幕值），再次确认已授权状态稳定才发一次 GO。软件目标 100 ms，板端独立截止保持。取消、异常、完成后均停止，不重复，不删除标记。
4. 同一窗口紧急停止用 Ctrl+C 尝试发 ETX。只有 COM17 空闲时使用 `python -B client.py stop`。LED3 意外点亮、发热、异味、失联等优先安全物理断电。软件 STOP 无法替代断电。实验后继续拔离 B 和舵机。
5. 保存新目录下 logs/时间戳/ 内 rx.log、io.jsonl、summary.* 或 failure.json。输出 HOLD 也要保留。需要离线解析时使用 `python -B client.py parse .\logs\实际目录\rx.log`。

累计 tx_fail 包含普通遥测写失败。仅在其与 log_drop 相等、控制丢失和截断为零、连接内各帧计数稳定、GPIO 和锁存检查全部通过时允许进入人工挑战。全程保留绝对值和增量。若挑战后发生变化，终止并尝试 STOP。历史 tx_fail 非零时板端完整性判据可能输出 SHUTDOWN_UNCONFIRMED，客户端保留原判定，另列 observed_sequence 供分析。即使样本全低也不能自动放行。请勿据此重做实验。
