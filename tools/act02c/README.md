# ACT02C · PAD-R1

仅 PetFeeder-ACT02C-PAD-R1.zip 允许原板单次隔离实验。B1 和 SERVO 的 REVIEW-HOLD 包禁止部署，仅可 verify、report、test.py。example.log 全为模拟数据。

1. 从始至终物理拔离电池 B 与 MG996R，U4 空，不接任何外部电源、表笔或反馈线，保持原逻辑供电。现场有人可随时物理断电。关闭所有 COM17 程序。LED3 应始终暗，意外亮灯、发热、异味或失控立即安全断电。不得接入 5 V 到 MCU。
2. 在新目录用 ESP-IDF PowerShell 和 Python 3.10+、pySerial 3、esptool 4/5。先执行 python -B bench.py verify 和 python -B test.py，均不访问串口。
3. 确认 ACT02B 证据已保留并接受换版复位丢失旧 RAM 锁存的后果，再执行 python -B bench.py flash。输入 B-OUT SERVO-OUT 和 RESET ACT02B FLASH R1。核验 USB 身份、读回分区及 ACT02B 应用，备份本地，仅写 0x10000 一次。读取和写入均可能复位。旧故障结论继续有效。等待 USB 重新枚举和启动稳定。
4. 仅一次 python -B bench.py pwm-test，输入 B-OUT SERVO-OUT。同连接自动查状态。14 秒内照屏幕键入 GO 空格 数字。开始后不要拔 USB。仅 1500 µs，100 ms 软件目标。第 5 个下降沿中断屏蔽输出，独立截止仍生效。正常后自动 ETX 请求最终 STOP 回执。紧急时 Ctrl+C 尝试发送 ETX，端口空闲且需要紧急停机时才另用 python -B bench.py stop。独立 status 仅供排障，另开串口有复位风险。
5. 仅 exchange 和 digital_samples_ok 同时为 true、无意外亮灯及复位才进入人工复核。预期 5 对、4 周期、falls=5、fenced=1、fault=0、restored=1。任何异常、取消或未收到 STOP 均停止，不重试。保留所有 LOCALAPPDATA/PetFeeder 下标记。上传 logs 内本轮 rx.log、io.jsonl、summary.json、capture.csv、failure.json（如有）及 stage-*.log，备份 bin 留本地。
6. 仅离线回放 python -B bench.py report 路径到rx.log。GPIO2 PAD 结果不代表 5V_SERVO 或 U3 输出验收。trial.csv 中 actual_duration_ms 只填独立观测动作，未观测留空。
