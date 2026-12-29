# H05-B1-PWR-R2 收发审计与软件验收

2026-12-22。软件回归通过。Windows USB 与 B1 电气 BLOCKED。首先参阅 [COM17 DRY 交接](h05b1-r2.md)。本次没有操作实机。

## R1 证据和故障边界

五份 logs/H05-B1-PWR-20261222-231*.log 的字节摘要与 [R1 时序](../logs/h05p-r1-field.txt) 一致。231455 是旧状态。231515、231535、231552、231603 首拍约在 GO 后 47、52、41、46 ms，写失败耗时 110、109、110、109 ms。按板端高低时间戳，500 ms 请求持续 300.488 ms，2000 ms 请求持续 320.839 ms，1000 ms 请求的心跳和 off 均超时，缺完整关断证据，末次 500 ms 持续 11.006 ms。第三次尾部与第四份实验日志开头存在截断、视觉混行。前两次 lost、最后一次 manual 均可能受清理时序影响。没有轨压证据。

| 层次 | 核查依据及解释 |
|---|---|
| RX 反压 | R1 的 components/hx711/weighing_task.cpp 中 service 直接调用 usb_serial_jtag_ll_read_rxfifo，每轮至多 64 字节或一条命令。该构建未启用 debug_transport，没有应用驱动安装、驱动 RX/TX 环或相应数据中断。IDF esp_driver_usb_serial_jtag/src/usb_serial_jtag.c 定义硬件端点 64 B。读取不及时可阻塞 PC 写。 |
| 调度 | 称重优先级 3，未绑核，每轮采两路、处理持久化结果和命令、发布，约每秒报告两路，再延迟 1 tick。100 Hz 下不能由 10 ms 推出最大服务间隔。ESP-DL 3.3.15 的 dl/module/src/dl_module_base.cpp 第 69、158 行在双核分发时将 dl_mc0/1 分别绑核并继承调用者优先级。vision_task.cpp 创建的视觉任务为 5。两核同时忙是候选因素，R1 无调度轨迹，不能直接归因。 |
| TX 拥塞 | 原 sdkconfig 为 UART0 主、USB 辅。IDF esp_vfs_console/vfs_console.c 第 82–85 行镜像写，读只到主端。usb_serial_jtag_vfs.c 第 78、154–205 行无驱动方式逐字节轮询，自上次成功起最多约 50 ms，随后可能丢字节，write 仍可返回请求长度。每次成功重置计时，整行无此上限。ESP_LOG v1 默认 vprintf，stdio 流锁与 USB VFS 递归锁只保护相应调用，不能保护跨调用帧或直接 LL 写。R1 控制也走 ESP_LOG，不能由混行认定有第二个 RX 或并发直写。 |
| 断联和应用超时 | usb_serial_jtag_connection_monitor.c 第 26–87 行初始假定连接，CPU0 tick 读清 SOF，3 ms 容忍折算在 100 Hz 为 0 tick。一次采样缺 SOF 即可能报告断联，恢复可回到连接。不能判定是物理拔线、主机挂起或其他 SOF 异常。R1 Guard::link 与 lease 到期共用 lost，off 可改写为 manual。 |
| Windows | 原 power.py 没有并发写或显式串口 flush。同一线程负责 input、读 256 B、写、打印和逐行文件 flush，人工输入、写阻塞及磁盘/终端等待都可能停止排空。pyserial 的 serialwin32.py 在 _reconfigure_port 设置 COMMTIMEOUTS，write 调用重叠 WriteFile 并等待完成，短写可抛 SerialTimeoutException。约 109–110 ms 与 100 ms 配置相容，不能推出设备处理时间。当前环境无 COM17 驱动状态。 |

参考 [Espressif ESP-IDF v5.5.4 USB Serial/JTAG Console](https://docs.espressif.com/projects/esp-idf/en/v5.5.4/esp32s3/api-guides/usb-serial-jtag-console.html)。本地 IDF 路径以上均相对 $IDF_PATH/components，工程源码相对 firmware/petfeeder。若 R2 失败，先对齐主机 plan、actual、write_ms 与板上 id、seq、gap_us。service_us 和 backlog 同涨优先查调度与入环，tx_fail、tx_us 和 lost 增长对照 low，SOF 异常查总线、驱动、电源及重枚举。主机写超时但 RX 服务稳定且无明显积压时，继续采集 Windows CDC 与 USB 总线证据。没有 USB 实测前不能宣称根因已消除。

## R2 路径及资源

- 两个 sdkconfig 保留 UART0 主控制台，辅助 NONE，禁用 USB debug。原生 printf 仅到 UART。esp_log_set_vprintf 将正常 ESP_LOG v1 格式化后零等待入独立日志队列。唯一 USB TX 任务优先取控制快照，整帧单次写入，不调用 flush 或 wait_tx_done。IDF usb_serial_jtag.c 第 265–290 行 mutex 和 ring 各最多请求 1 tick，此配置应用只有一个写者。排队失败、短写和日志丢弃可见。无连接时无法保证回执到达。
- app_main 首调 initialize，主任务 CPU0，唯一 driver_install 在该核调用 esp_intr_alloc，flags=0，不能假设缓存关闭期间能正常服务。RX/TX 字节环各 2048 B 动态分配，另有驱动对象、同步和环管理开销。第 145–151 行 ISR 将数据送入环，未检查 xRingbufferSendFromISR 的结果，严重过载时可能直接丢包。读取 128 B、阻塞至多 1 tick，连续 8 批后让出 1 tick。CPU0 RX 6 高于双核视觉工作线程 5，TX 5 未绑核，称重 3、写入 2、环境和 OLED 2 均未显式绑核。优先级仅为源码分析后的初值。
- 固定 64 B 行缓冲，在 RX 栈中。称重四槽，每槽 65 B，控制六槽，每槽 112 B，日志八槽，每槽 384 B。含静态队列控制块分别 348、760、3160 B。RX/TX 栈 3584/5120 B，两任务控制块共 680 B。TX 帧缓冲 832 B 在栈内。静态开销已计入下表，不重复累加。运行时堆和栈需实测。标定写入从排队到原任务安装结果全程互斥，保留 hx_deploy_f、原记录、算法和 OLED 页面。
- CPU0 的 100 Hz IRAM tick 与 RX 用同一短临界区，锁内只做内存状态、寄存器和单调计时。GPIO1 预清再设输入输出，GPIO2 下拉输入，检查复用、输入使能、输出禁止和电平。ESP32-S3 gpio_reg.h 中 W1TC 为 0x6000400c，W1TS 为 0x60004008。tick 反汇编仅调用 IRAM 临界区函数与 esp_timer_get_time。即使 TX 任务卡住也不持有关断锁。SOF 标志由 RX 采样，失去 RX 调度时仍由 tick 独立执行租约和截止保护。CPU 完全停顿或长时间屏蔽中断不在软件保证范围内。
- R2 客户端使用持续读线程、独立文件线程及唯一写入者。115200、8N1、读 10 ms、写 100 ms，xonxoff/rtscts/dsrdtr、DTR 和 RTS 关闭。40 ms 绝对单调计划，不突发补发。异常停止，仅尽力一次 STOP，保留原异常。控制帧匹配 profile、字段集合、状态和 ID。人工授权仅在单独 manual 流程允许。DRY 只发送 usb bench 和只读 weight status。

| 构建 | 静态 DIRAM B | 相对原版 B | 静态余量 B | BIN B | tick 地址 |
|---|---:|---:|---:|---:|---|
| 原 H05-B1-PWR | 142831 | 0 | 198929 | 见原包 | 0x4037bb60 |
| R2-DRY | 157055 | +14224 | 184705 | 2975456 | 0x4037bb1c |
| R2 | 157119 | +14288 | 184641 | 2976224 | 0x4037bb20 |

两包均按 flash_args 使用 esp32s3、DIO、80 MHz、16 MB。bootloader 0x0，partition-table 0x9000，应用 0x10000，跳过 0xA000 起 NVS 和 PHY。见 [全量摘要](../logs/r2.sha256)、[ELF 和包检查](../logs/r2-elf-final.log)、[历史校验](../logs/r2-check-final.log)。两份 ELF 各一处驱动安装、读取、写入调用，均保有 SOF 钩子，无 LEDC、原舵机、出粮、喂食或 OneNET 执行符号。仅真实版 bench 路径有一处 W1TS 引用。

## 本地证据

[CTest](../logs/r2-host.log) 21/21。[客户端和故障模拟](../logs/r2-usb.log) 包含写超时、接收受阻、半帧、断开、错误 profile、模拟授权取消与退出、原称重和台架 PTY、物模型 2/2。C++ 测试以替身运行实际 R2 收发、队列和 tick 代码，覆盖强制 TX 失败和 USB 标志变化。Linux PTY 以主机时钟推进 C++ 模拟端，[长测](../logs/r2-pty-long.log) full 三次和 low 一次均持续 60 秒，每轮 1499/1499，缺号 0，最大间隔依次 40.950、40.834、40.858、40.844 ms。模拟无相机、外设、真实 FreeRTOS 调度、USB 硬件或 Windows CDC 驱动。模拟 heap_min、stack 和 service_us 不能用于实机结论。
