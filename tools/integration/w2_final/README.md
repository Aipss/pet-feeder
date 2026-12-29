# INT01-B Windows FINAL-R3

使用 Windows 本机受限、非同步目录。两个包分别解压，保留原始备份，禁止混放。BIN、ZIP、原始日志、板卡绑定和所有现场文件均敏感。先按总控外部 SHA256 对比 Get-FileHash，再运行 check。不要再运行旧版 ACT04 引导预检脚本。Python 3.10–3.12，pyserial 3.5，esptool 4.9.0（W1 环境）或 4.14.0。使用安装依赖的同一 Python。不要将整个目录发给他人。

**电池 A 与 USB 必须同时连接。仅 USB 时 W1 已观察到外设没有有效采样。电池 B 和 MG996R 必须保持物理断开。** 确认 COM17 独占、无其他串口工具、已获总控更新和复位批准。不要改变接线，不要依靠软件禁用替代物理隔离。

## 预检

在对应目标解压目录运行。check 和 preflight 不访问串口。默认从 %LOCALAPPDATA% 下 PetFeeder/W1/20261230-044943/verified.json 读取原始 W1-R1 回执。需要时可用 --receipt 指定同一原件的本地路径。若字段不兼容，保留原件并报告 HOLD，不修改回执。

    py -3 -B switch.py check
    py -3 -B switch.py preflight SENSE

## 切换

以下命令每次只选一条。SENSE 到 FULL 在 FULL 目录，SENSE 到 CORE 在 CORE 目录。

    py -3 -B switch.py install SENSE --exclusive

FULL 到 CORE 进入 CORE 目录，先预检再更新。

    py -3 -B switch.py preflight FULL
    py -3 -B switch.py install FULL --exclusive

任一已知 W2 版本回到 SENSE，在与当前版本一致的包中执行对应一条。恢复使用已固定摘要的 sense.bin。CORE 到 FULL 须先单独批准回到 SENSE。

    py -3 -B switch.py restore FULL --exclusive
    py -3 -B switch.py restore CORE --exclusive

仅在授权后按提示输入确认语。第一次允许进入下载模式。设备身份、R3 前 22272 B、分区、源 APP 全长、芯片与保护状态核对并完成启动区、分区、NVS、PHY 和整段 factory 备份后，第二次确认才写入 0x10000。仅写 APP。回读按完整目标长度逐字节核对，复核所有保护区。无自动重启、重试或恢复。遇到异常尤其是部分写入立即停止，保留 W2-* 目录交总控。禁止强制写、擦除或恢复旧 NVS。短应用覆盖后尾部可能仍有敏感数据。

## 启动与取证

看到 PASS full APP readback 后仅在总控允许时启动。在刚执行切换的同一目录使用一条接收命令。尽早打开接收器，端口需已枚举。工具不复位，不回传数据。启动采集同时生成回执，后续更长的独立采集使用 capture。不要同时运行两个接收器。单段最长 3600 秒，Windows 失去 COM17 后须核实再开新段。不能补录打开端口之前或 USB 断开期间的字节。

    py -3 -B switch.py startup --exclusive --seconds 180
    py -3 -B switch.py capture --exclusive --seconds 600

每次更新独立 W2-* 目录，readback.json 保留 Flash 证据。capture-* 下 monitor.log 为接收的全部原始字节，records.jsonl 为解析行，source.json 关联版本和安装回读摘要，capture.json 记录完整性，sensors.json 给出重量、稳定、双环境、视觉和联网观测。安装后启动记录为 ACT06-R1-installed.json，恢复为 SENSE-restored.json。保留原始数据，禁止跨复位合并统计。若另一个包已重刷，不得在旧包继续登记。

核对 GPIO1/2 LOW，Hopper Rev7、Bowl Rev12，两路重量值、稳定度与实际载荷，双环境新鲜度，启动及内存低水位。仅 FULL 产生 @V4。两款均无 W1 JPEG 导出。只有观察到 WiFi、SNTP、MQTT 在线和平台应用 ACK 后才进入云验收，传感器有数据不等于云通过。用 py -3 -B stats.py 对应目录下的 records.jsonl 分析。断网实验单列。回到 SENSE 无 @S1 和 @V4，网络与融合状态不适用。
