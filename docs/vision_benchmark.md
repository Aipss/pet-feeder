# S03 视觉稳定性与性能测试

## 宿主机执行

沿用 S01 固件。在宿主机核对 USB by-id、设备读写权限和占用。退出 viewer、monitor、probe 等串口读者后运行。工具用 pyserial 独占锁。

```bash
# 从项目根目录运行
ls -l /dev/serial/by-id/ /dev/ttyACM0
test -r /dev/ttyACM0 && test -w /dev/ttyACM0
fuser -v /dev/ttyACM0
P=/home/aipss/miniconda3/envs/petdebug/bin/python
"$P" -B tools/vision_debugger/benchmark.py --port /dev/ttyACM0 \
  --frames 1000 --timeout 900 --output logs/captures/s03_benchmark \
  --sample-every 250 --progress-every 10
```

每次运行单独创建私有 run 目录。默认关闭图像采样。指定间隔后按有效包序号保存未经重编码的 JPEG 和无 Base64 的 JSON。进度输出到 stderr。

- `report.json` 记录时序、错误、终止原因、检测和按启动划分的统计。伪串口自动标记为 `source: pty`。
- `frames.jsonl` 逐有效包记录元数据、JPEG 字节数、接收时间、顺序及启动段。`events.jsonl` 记录校验错误、启动变化、串口错误和停测事件。
- 达到目标且无损坏、序列异常或启动变化时退出码为 0。异常或未达到目标返回 1。Ctrl+C 返回 130，保存报告并释放串口。串口打开失败时报告包含 errno。

## 如何解读

- 首帧等待从尝试打开端口前计时。接收 FPS 为（有效包数 − 1）÷ 首末有效包时间差，并报告最大帧间隔。总体频率跨启动段，同时提供逐启动段统计。重复包是有效包，也单独计数。
- 主机包校验率分母为通过及未通过验证的可识别前缀包数之和。普通启动文本、无前缀残片、结束时仍在途的帧和完全未到达的帧无法计入。截断计数根据已识别前缀及 JSON 末端或字符串内报错的特征。协议缺少长度和校验和，部分截断与损坏无法区分。
- 缺号按每次启动从首帧到最高序号之间仍未见到的帧计算。前跳时发现的位置另计，迟到补齐仍计入乱序。序列支持 32 位回绕。设备采集和解码失败发生在编号前，USB 包也没有设备端失败计数。
- S01 仅传 CatDetect、DogDetect 耗时。报告提供均值、最小/最大、P50/P95/P99。Capture、JPEG Decode、Pipeline、USB TX 耗时为 `null`。Linux 收包频率单独记录。
- 堆快照采于 USB 发送前，RGB888 已释放，JPEG 和 Base64 缓冲仍保留。每个启动段以正向帧统计内部剩余、内部历史最低、内部最大连续块、PSRAM 剩余，提供首末差值、范围、首末窗口各最多 50 帧的中位数和相对帧号的趋势斜率。判断持续变化应结合实际空闲量和逐帧记录。历史最低量下降可能来自一次峰值用量。PSRAM 历史最低量及最大块未由协议提供。
- 空帧、猫正、狗正、双正及按类置信度分布来自设备输出。准确率需要独立人工真值。

## 单独执行关闭读端恢复

连续测试结束后另起两次短测。第一次退出后保持设备供电，等待 3 秒再打开。核对两次的启动标识及收帧进展。若重开时收到预期残包，报告会记入第二次统计，达到短测目标仍可能返回 1。

```bash
"$P" -B tools/vision_debugger/benchmark.py --port /dev/ttyACM0 \
  --frames 5 --timeout 15 --output logs/captures/s03_recovery_before
sleep 3
"$P" -B tools/vision_debugger/benchmark.py --port /dev/ttyACM0 \
  --frames 5 --timeout 15 --output logs/captures/s03_recovery_after
```

物理拔插由现场用户单独执行，记录设备重新枚举、恢复时间、启动标识变化。GUI 在端口释放后按 [S02 使用说明](../tools/vision_debugger/README.md) 验证。

## 本次证据

- **实机 BLOCKED。** sysfs 确认宿主内核枚举 Espressif USB JTAG 303a:1001、ACM 166:0。当前沙箱无串口节点，检查指定节点的权限和占用请求被审批策略拒绝。端口权限与占用待宿主机确认。实机测试 ENOENT，读取 0 帧，性能与内存均无样本。无图形桌面，S02 仍为 PARTIAL。 [预检](../logs/s03_preflight.log) · [实机尝试](../logs/s03_device.log)
- 正常伪串口回放循环发送 3 组 S01 历史样本，使用连续测试序号。共 1000 个有效空检测帧，0 损坏、缺号、重复、乱序、重启，保留 4 对样本。回放时序约 2069 FPS，最大间隔 4.09 ms，均为主机回放指标。Cat/Dog P95 为 300.191/301.564 ms，内部和 PSRAM 空闲量首末差均为 0 B，均来自重复历史样本。 [伪串口测试](../logs/s03_benchmark_tests.log)
- 独立故障测试收到 6 个有效包和 6 类故障包。各 1 个无效 JSON、非法 Base64、JPEG 解码失败、尺寸不一致、截断及超长。计出 1 个未补缺号、1 个重复、1 个乱序及 1 次模拟启动变化。关读端 2 秒后重开收到 2 帧并跳过 1 个注入残包。超时、Ctrl+C、释放串口及 S01/S02 软件回归通过。 [基准日志](../logs/s03_benchmark_tests.log) · [回归日志](../logs/s03_s02_regression.log)

## S02R 补审宿主机实测

S03 更新为 PASS。宿主机报告与 1000 行数据一致，同一启动内帧号 137–1136，2.123 FPS，最大帧间隔 0.542 s，1000/1003 包通过校验。3 个截断事件均早于首个有效帧，之后无缺号、乱序、重复、重启或串口错误。Cat/Dog P95 为 123.254/122.626 ms。设备统计为 980 空、11 猫正、9 狗正，4 对间隔样本与对应逐帧记录一致且均为空。

内部 RAM 空闲首末均 192407 B。PSRAM 原始首末差 −3584 B，与 JPEG 大小强负相关（r≈−0.9994）。在发送前同采样阶段、将 JPEG 大小作为协变量拟合后，趋势约 −0.032 B/帧。该次测试未见持续性异常下降。停读恢复使用 S01 同版固件的独立实机证据，关闭读端 3 秒后同启动从帧 113 恢复至 119。物理拔插仍待验证。S02R 将 GUI 改为可选，S02 验收见工具说明。

[实机报告](../logs/captures/s03_benchmark/run-lzyl97l_/report.json) · [逐帧及样本审计](../logs/s02r_s03_audit.log) · [S01 恢复前](../logs/s01_reopen_before.json) · [S01 恢复后](../logs/s01_reopen_after.json)
