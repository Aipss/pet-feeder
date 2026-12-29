# H03-B 双路 UART 温湿度

ROOM 使用 UART1 RX GPIO38，TANK 使用 UART2 RX GPIO39。两路均为 9600 8N1、关闭流控并仅配置 RX。固件复用 Deploy Board 定义，上电等待 500 ms 后启动。UART0 保持调试用途。

## 协议及状态

H03-A 实测两路约每秒输出一帧，各采集 2160 B。示例 `R:047.5RH 023.8C\r\n` 和 `R:046.6RH 024.1C\r\n`，均为 16 字节正文加 CRLF。湿度在前，温度在后。模块芯片型号及负温编码仍待确认。

`environment_uart/parser.*` 为主机可编译的纯 C++。解析器缓存 16 字节正文，兼容 CRLF、CR、LF 和任意读取分片。校验前缀、数字、分隔符及单位，湿度范围 0.0%–100.0%，温度使用实际无符号三位格式。溢出后丢到下一行界，一次坏帧只计一次。协议中未观察到校验字段。内部使用 0.1 定点值，快照以 °C 和 %RH 提供。

`environment_uart/uart_sensor.cpp` 由单任务轮询，每路各有 RX 环形缓冲、UART 事件队列、解析状态、采样时间、超时和计数。UART 错误后按帧边界重新同步，初始化失败独立重试。首次有效、异常转换、恢复及周期异常统计写入日志。任一通道的失败不影响另一通道。

`system_state::read_environment_pair()` 一次复制 ROOM 和 TANK，两路分别按 `CONFIG_PETFEEDER_UART_ENV_STALE_MS` 过期，默认 3500 ms。无新数据或持续异常时通道标记无效。有效帧重置连续错误数。任务创建失败时双通道报告 `TaskUnavailable`。UART 模式下原有 `read_environment()` 读取 ROOM，历史 I²C 状态接口继续保留。OneNET 物模型沿用现有字段。

## 验证

Linux ESP-IDF v5.5.4 在 `firmware/petfeeder` 执行 `./build_deploy.sh D`，构建目录为 `build/deploy-D`。配置包含 defaults、deploy、network_monitor、ssd1309、environment_uart。D 使用双路正式采集，A/B/C 和 H03-A 探测入口继续保留。板级编译检查禁止混用 UART Probe 和正式驱动，并保持执行器安全锁。

主机使用 `cmake -S tests -B build/host -DCMAKE_BUILD_TYPE=Release`、`cmake --build build/host --parallel 12` 和 `ctest --test-dir build/host --output-on-failure`。日志位于项目根目录 `logs/h03b-host.log` 和 `logs/h03b-build.log`。

H03-B 需人工板端验证双通道同时更新、断开一路超过 3500 ms 和恢复输入。后续可在确认实测状态后扩展 OLED 双路界面与 OneNET 粮仓属性。

## H03-B1 接收诊断

每路的 `first_rx` 记录首个正返回值及其字节数，下一行显示最多 32 字节 HEX。`first_rx_stats`、`first_valid_frame`、`first_parser_invalid` 或 `first_parser_overflow`、`first_stale` 带计数快照。两种首个解析错误日志只取最先发生的一种。每路在本次启动内各打印一次首包、首个有效帧、首个坏帧及首次过期。

计数列包括 `read_ret`、`reads`、`bytes`、`first_n`、`fifo_ovf`、`buf_full`、`frame_err`、`parity_err`、`break`、`parsed`、`bad`、`partial`。硬件错误额外打印原事件类型、清空前软件缓冲长度和查询/清空结果。其预读快照用 `read_pending=1` 表示此时尚无实际读取返回值。负返回值单独记录为 `read_error`。事件计数对应被任务消费的 UART 事件。

事件处理仍先于每路非阻塞读取。正常数据事件被消费后从 RX 环形缓冲读取，硬件错误保留原有清空行为。CR/LF 分片由主机回归覆盖。实机调度遗漏需要结合两路时间戳、FIFO 和缓冲溢出计数判断。
