# N16R8 资源审计

## 编译统计

v5.5.4，240 MHz，Flash 16 MiB，Octal PSRAM 配置 80 MHz。partitions.csv 的 NVS 0xA000 / 20 KiB、PHY 0xF000 / 4 KiB、factory 0x10000 / 8192000 B，无 OTA 槽。两个分区表 SHA256 相同，见 [B3](evidence/base.txt)、[P](evidence/probe.txt)。镜像取实际文件长度，含填充。

|字节|B3 离线|P 联网探针|
|---|---:|---:|
|应用 bin|2962672|3624016|
|factory 剩余|5229328|4567984|
|idf.py size 估计镜像|2962555|3623907|
|DIRAM 已用 / 341760|145247|202887|
|DIRAM 链接余量|196513|138873|
|其中 .bss / .data|32104 / 26276|53112 / 33980|
|DIRAM .text / vectors|85839 / 1028|114767 / 1028|

P 增加 661344 B 镜像、57640 B DIRAM。链接余量无法直接作为运行堆。编译仅见 ESP-DL 未使用变量等警告。无 FULL 统计。

## 所有权

* board/camera_pins.hpp 与 board.hpp Deploy。XCLK 15，SCCB I²C1 4/5，D0–7 为 11/9/8/10/12/18/17/16，VSYNC/HREF/PCLK 6/7/13。esp32-camera 2.2.0 target/esp32s3/ll_cam.c 由 LCD_CAM 分频产生 20 MHz，保留 LEDC 0/0 字段。ACT04 若独立使用为 GPIO2 低速 LEDC 1/1、50 Hz，MCPWM 组0 APB 80 MHz 双捕获通道监听同一脚两边沿，无第二输出。P 的 demo_start 仅将 GPIO1 预置低并配置输入输出，GPIO2 下拉输入，无 PWM、供电使能或台架任务。
* I²C0 41/42、100 kHz，SSD1309 0x3C 与相机同址分总线。ADS1115 0x48 AIN0/1 仅预留电池，今后须复用总线所有者。UART1/2 RX38/39 各 9600，禁 probe。仓 DT40/SCK21、碗 DT47/SCK14。38–42 不并用 SD 或外部 JTAG，48 不分配。UART0 43/44 保留控制台。
* USB Serial/JTAG 19/20 由 demo_tx 路径独占，@D1 约 400 ms 优先，@B3 元数据低优先，写超时 0，可能丢帧。禁第二控制台、debug_transport、R2、校准写入、多个 Windows 读者。ESP_LOG 仍走 UART0。若要求全量 USB 文本需同一队列限流封装。
* S 加载 hx_deploy_f 的 hopper/bowl，区别于 hx711_cal。网络初始化 NVS，STA 采用 WIFI_STORAGE_RAM。onenet/commands 和 feeding/ledger 为受控功能，不能假定已写入。应核对空闲项、记录版本、CRC、开机初始化顺序和回退兼容性，不擦除。相同分区表不证明 W1 可恢复。

## 调度及动态预算

按源码列优先级 / 栈字节。普通 xTaskCreate 未绑核，静态栈已在链接占用内。vision 5/6144 串行双模型并调用融合，weighing 静态 3/6144，uart_environment 2/3072，environment 2/5120，demo_tx 静态 2/5120。P 增加 STA 3/4096、time_service 2/4096、onenet 2/6144、MQTT 3/6144，合计额外 20480 B 栈预算，未含系统任务。main、Wi-Fi 和 cam_task 在 CPU0，摄像头优先级 configMAX_PRIORITIES−2、4096 B，lwIP 和 MQTT 未固定核。FULL 另有 feeding 3/4096，ACT04 bench 固定 CPU0 6/12288，不可直接移植。双核 idle TWDT 40 s，INT WDT 300 ms。关注重连、采样临界区、推理和中断延迟。

理论值来自 sdkconfig、cam_hal.c、camera.cpp 和 cloud_task.cpp。QVGA 单 PSRAM JPEG 帧自动预算 15360 B 加对齐，RGB888 230400 B，模型权重在 Flash，解码临时区、双模型常驻与推理峰值待测。PSRAM DMA 关闭，DMA 缓冲配置上限 32768 B，内部保留池 32768 B，不能视作可供 TLS 使用。Wi-Fi 静态 RX 10、动态 RX/TX 各上限 32。mbedTLS 内部分配，收发内容上限 16384/4096 B，另需握手、证书等。各上限不可简单相加推导峰值。MQTT 缓冲 1024、outbox 4096、12 个通知，回调零等待入队，云任务 enqueue，订阅、断线销毁及 TLS 可能阻塞，网络超时配置 6000 ms。保持云操作与采样和截止保护隔离，记录溢出、丢帧、超时和恢复。

## 历史实测与判定

[S14R](../onenet_board_test.md) 在无秤、屏和双 UART 时内部 free 从 74883 降至 47107 B，最低仅 3859 B，最大连续块 9728 B，PSRAM 空闲 6579512 B，视觉和云栈最低余 2948/1372 B。H03-C 屏任务旧栈仅余 188 B，现配置 5120 B。两份旧测不能相加。当前 P 无运行样本，**内部 SRAM 和连续 DMA 块是首要风险，同板并发未证实**。

后续单独获准后，建议每轮限 120 秒或 240 帧，依次测启动、首帧、TLS 握手、稳定上报、一次断网恢复，超时即停。记录各阶段 internal / DMA / PSRAM free、min、largest、各任务栈水位、推理时延、双秤年龄、UART 新鲜度、USB 缺帧、MQTT 确认及看门狗。分配失败、异常复位或持续失效停止验收。优先评估静态通知与非 DMA 临时区迁移、握手错峰，暂不叠加 JPEG 上传。
