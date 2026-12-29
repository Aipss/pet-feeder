# ACT02B 单次隔离 PAD 采集

仅限 profile 1。B1、SERVO 两个 REVIEW-HOLD 封存包只可 verify、report 和离线测试，不可上板。下列现场操作仅适用于 PetFeeder-ACT02B.zip。

- 同一块板、跳线和逻辑供电不变，B 电池与 MG996R 从开始到结束完全拔离，U4 空，不接外部供电、表笔、5 V 反馈线。有人监督，可立即物理断电。LED3 应始终暗。出现异常亮灯、异味、发热立即安全断电。保留旧包、使用标记、全部故障证据。
- ESP-IDF PowerShell，Python 3.10+、pySerial 3、esptool 4/5，关闭所有占用 COM17 的程序。新目录执行 python -B bench.py verify 和 python -B test.py。默认不连接设备。example.log 是合成数据。
- 换版读回一开始就可能复位，会失去当前 RAM 故障锁存。仅接受这一换版后果且已保留故障归档才人工执行 python -B bench.py flash。输入 B-OUT SERVO-OUT 和 RESET ACT02A FLASH PAD。读回并校验 ACT02A 分区表和应用，备份只保留本地，只写 0x10000 应用。烧录后不会自动测试。重新枚举后等待启动稳定。
- 单独执行 python -B bench.py pwm-test。确认 B-OUT SERVO-OUT。同一连接先查状态再发挑战。14 秒内键入 GO 加空格和屏幕数字。仅固定 1500 µs、100 ms、5 个预期脉冲。所有尝试包括取消均消耗预留标记。禁止重复。当前连接 Ctrl+C 尝试发 ETX。COM17 空闲时才用 python -B bench.py stop。STOP 会终止本次资格。独立 status 仅供排障，开关串口有复位风险。
- 任何失败停止并保留 logs 子目录。上传采集目录的 rx.log、io.jsonl、summary.json 或 failure.json，不上传备份镜像。保留 LOCALAPPDATA 下 PetFeeder 的全部标记。离线重算用 python -B bench.py report 日志路径。不要连接电池 B 或舵机，不以 PAD 结果判断 U4 轨压。
