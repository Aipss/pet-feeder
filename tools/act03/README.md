# ACT03 · 仅 PetFeeder-ACT03-B1.zip 可上板

SERVO-REVIEW-HOLD.zip 禁止上板，仅可离线验证及分析。example.log 是合成数据。POWER_ONLY 仅限原板、原逻辑侧供电、原两路独立 2S、舵机物理拔离、U4 只接表。一次 1000 ms 目标，不能重试，不会自动启动。500 ms 是历史诊断档，1980 ms 是旧软件上限，不是本次授权。软件截止无法代替物理切 B。

## 准备

1. 保留所有旧包、使用标记和故障日志。换版复位会丢失 RAM 锁存，不改变历史结论。MG996R 和 B 全程拔离直至软件明确提示接 B，MG996R 本轮一直拔离。关闭 COM17 占用程序。
2. 断电时先固定绝缘表夹。黑线 COM 接 U4.1 GND，红线 V 插孔接 U4.2 5V_SERVO，直流电压档，固定量程覆盖 8.4 V（如 20 V），U4.3 不接。严禁电流档或电阻档。无法安全固定、防相邻针短接，或无法随时拔 B 就停止。电池放置稳固，抓绝缘插头不拉导线。B 必须能单动作断开。操作者不能同时操作键盘和随时切 B 时，由第二人负责插头。
3. ESP-IDF PowerShell，Python 3.10+、pySerial 3、esptool 4/5。新目录执行 python -B bench.py verify 和 python -B test.py。不开串口。
4. 恢复原主控供电。B 和舵机断开，python -B bench.py flash，输入 B-OUT SERVO-OUT 和 RESET ACT02C FLASH ACT03。自动核对 COM17、分区和当前 ACT02C 应用，备份本地，仅写 0x10000。等待 USB 枚举和正常启动。FLASH.used、TRIAL.used 独立保存在 %LOCALAPPDATA%/PetFeeder/ACT03-B1，禁止删除或换账户重复。
5. B 仍拔离，python -B bench.py power-test。输入 B-OUT SERVO-OUT。客户端打开 COM17 并在同一连接预检。启动手机录像，画面同时拍表、LED3 和屏幕，避免拍到个人资料。仅见 Connect B now 才接入 B。默认读数稳定显示零且 LED3 暗才输入实际零读数，再输入 U4 ZERO。若非零、发热、意外亮灯、异味、复位或接触不稳，立即拔 B 并取消。客户端再次检查启动标识及关断状态。14 秒内按屏幕键入 GO 空格 数字。
6. 正常仅亮约一秒。任何异常、超时、灯持续亮、明显过压、关断后持续供电或未收到结果，立即拔 B，勿等软件。当前连接 Ctrl+C 尝试 ETX；空闲时独立 python -B bench.py stop 仅作补充。勿以 STOP、灯灭或 GPIO 低代替物理断电。
7. 若正常熄灭且表值下降，记录使能段实际显示及关闭后约 1 秒、5 秒的显示，随后立即拔 B，再按回车（提前紧急拔出则输入 CUT）。+1/+5 是主机估时。灯与表有滞后，录像不能还原瞬态。若出现 TRANSIENT_READBACK_HIGH 和 LOW_AFTER_REWRITE，仍会 HOLD 并保留 fault=1，已取得的读数可用，禁止重试。遇到 UNPLUG B NOW 提示立即拔 B，不为收集读数等待。
8. 将 trial.csv 复制到对应采集目录填写。未读到的值留空，备注是否提前拔 B 和拔出时刻。保留日志及录像。上传 stage-*.log、preflight、rx.log、io.jsonl、summary.json、failure.json（如有）及填写后的 trial.csv。两个备份 bin 留本地。离线重算 python -B bench.py report 日志路径。status 只在 B 拔离时用于排障，无需额外打开端口。

本次不自动判定轨压或放行运动。目标约 4.99 V，首次运动前的保守筛查为使能期间至少两次独立更新的显示稳定在 4.80–5.25 V，关断下降且 5 秒恢复表显零附近。单个、跳变或缺失读数仅能记录观察。任何异常先拔 B。另需审核启动负载、电平转换和关断证据。
