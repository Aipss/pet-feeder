# Carrier Board V1.4 · H00/H01

H00 审计以正式固件源码、锁定的组件源码和生成的配置为准。V1.4 为 **UNVERIFIED** 候选，映射未冻结。未在工作区找到实际 V1.4 原理图或独立的《PetFeeder 硬件外设集成与固件更新任务》文件，本会话给出的完整需求和历史 GOOUUU 排针图是板级审计输入。

## 实际资源

| 资源 | 源码与生效配置 |
|---|---|
| 工具链与依赖 | 本机 `idf.py --version` 和 IDF 标签均为 v5.5.4。锁定 ESP-DL 3.3.15、CatDetect 0.3.1、DogDetect 0.2.1、esp32-camera 2.2.0、dl_fft 0.8.0、esp_jpeg 1.3.2、esp_new_jpeg 1.0.2。 |
| 配置合并 | `sdkconfig.defaults` 自动带入 `sdkconfig.defaults.esp32s3`，随后按顺序加载 profile 和业务片段。已生成的 `SDKCONFIG` 会保留已配置值，切换组合使用新的构建目录和新配置文件。以生成配置核对实际开关。 |
| 芯片与分区 | ESP32-S3、240 MHz，Flash 16 MiB / QIO 80 MHz，Octal PSRAM 80 MHz。分区表 0x9000，NVS 0xA000 / 0x5000，PHY 0xF000 / 0x1000，factory 0x10000 / 0x7D0000。无 OTA 分区。 |
| OV3660 | `camera_pins.hpp` 的 GPIO15 XCLK、4/5 SCCB、6 VSYNC、7 HREF、13 PCLK、D0–D7 为 11/9/8/10/12/18/17/16，PWDN/RESET 为 −1。QVGA JPEG，质量 12，单 PSRAM 帧，`GRAB_WHEN_EMPTY`。双模型 224×224 Flash rodata，按模型区分猫狗，保留 ROI、多帧状态和过期检查。 |
| XCLK / LEDC | camera 2.2.0 的 `esp_camera.c` 在 S3 跳过 LEDC 出钟，`target/esp32s3/ll_cam.c` 通过 LCD_CAM 输出 20 MHz。Timer/Channel 0 仅为配置字段及板级保留。旧舵机低速 Timer/Channel 1、XTAL 40 MHz、50 Hz / 14 位，H01 未初始化。 |
| I2C | SCCB 使用新版 I2C 控制器 1，100 kHz。历史控制器 0 GPIO1/14 可共用给 SSD1306 与 I2C SHT40。V1.4 留控制器 0 GPIO41/42 给 SSD1309。 |
| UART | UART0 原生默认 TX43/RX44、115200，维护 REPL 只在旧控制台配置成立时启动。当前应用无 UART1/2 安装或路由调用。IDF SoC 默认 UART1 TX17/RX18 均为摄像头数据线，默认 RTS19/CTS20 与 USB 冲突，UART2 无固定默认 TX/RX。 |
| USB / JTAG | 原生 USB Serial/JTAG GPIO19 D−、GPIO20 D+，保留下载和调试。S14R 与 H01 联网配置使用 UART0 主文本和原生 USB 辅助文本，USB JPEG 关闭。GPIO39/40/41/42 分别为 MTCK/MTDO/MTDI/MTMS。实际板的 GPIO3 启动绑带与 JTAG 路由 UNVERIFIED，保持 eFuse。 |
| SD / RMT / LED | 应用没有初始化 SD/MMC、RMT、板载 LED 或 WS2812。依赖列表含驱动组件，与运行时占用是不同证据。历史引脚图 GPIO38/39/40 标示 SD CMD/CLK/DATA，实际 V1.4 连通性、上拉和串阻 UNVERIFIED。 |
| ADC | H01 无采样。ESP-IDF `soc/adc_channel.h` 确认 GPIO1 = ADC1_CH0。V1.4 电池 A 的 100kΩ/33kΩ 分压与换算 133/33 为设计值，UNVERIFIED / NOT_CALIBRATED。电池 B 为 −1。后续先测满量程、分压节点和共地，选 ADC oneshot 衰减，使用 ESP-IDF ADC 校准及万用表多点对照。 |

### V1.4 候选及冲突

| 功能 | 历史 GPIO | V1.4 GPIO | 条件和结论 |
|---|---|---|---|
| OLED SDA/SCL | 1/14 | 41/42 | MTDI/MTMS，确认实际复用及 3.3 V 上拉。只规划一块 128×64 I2C SSD1309。第二接口预留，默认无初始化。 |
| 环境 / 粮仓 SHT40 | 原 I2C 1/14 | UART1 RX38 / UART2 RX39 | SD CMD/CLK，39 兼 MTCK。3.3 V 电源及逻辑，9600 8N1，模块 TX → 主控 RX，双方共地。只用明确 RX 路由，TX/RTS/CTS 用 `UART_PIN_NO_CHANGE`，TX 缓冲长度 0，禁用流控。IDF 的 NO_CHANGE 保留原路由，需确认这些控制器尚无其他路由或驱动。H03 先有界采集原始 ASCII，采到真实帧再定义字段。 |
| 粮仓 HX711 DT/SCK | 39/38 | 40/21 | GPIO40 的 SD DATA/MTDO 支路需实测。S08 原映射来自 `board.hpp`，由 `weighing_task.cpp` 读取。保留 24 bit、符号扩展、A128、超时、滤波及分通道 NVS 标定，H04 重新确认标定。 |
| 猫碗 HX711 DT/SCK | 42/41 | 47/14 | 核对 3.3 V 逻辑、数据方向与通道身份。 |
| MG996R PWM | 21 | 2 | 历史图为板载 LED，应用无 LED 驱动。需要实测 LED 拓扑、负载、电平与复位波形。360° 连续旋转的速度/方向/停止语义待 H05，旧 CLOSED/PARTIAL/OPEN 只保留历史软件行为。 |
| SERVO_EN | −1 | 48 | 历史图为 WS2812 数据线。应用没有 WS2812 驱动。需核对电气连接、上电及掉电反灌、复位高阻瞬态、开关极性和默认下拉。GPIO48 一直作为保留资源，H01 不配置该脚。 |
| 电池 A / B | −1/−1 | 1/−1 | A 可保留为候选，B 未分配。两个功能默认关闭。 |

保持用户给定映射作为审计对象。GPIO21/48 对调仅供评估，GPIO21 作为关键使能可避开已知的 RGB 数据复用，但 GPIO48 改作 SCK 后仍须证明 WS2812 分支可隔离且不影响时钟。任何修改都需原理图、测量和用户确认。空 SD 卡槽不能证明支路或上拉消失。未验证期间舵机供电保持物理断开。将来获准占用 SERVO_EN 后，应在驱动输出方向前先把输出锁存写为关断电平，同时验证真实电源开关的默认下拉、上电、掉电、复位、USB/电池切换和棕断波形。

### 任务与内存

| 任务 | 核心 | 优先级 / 栈 B | 条件 |
|---|---|---|---|
| vision | 无绑定 | 5 / 6144 | 三个 H01 配置 |
| cam_task | 0 | 23 / 4096 | camera 2.2.0，`CONFIG_CAMERA_CORE0` |
| sta / time_service | 无绑定 | 3 / 4096，2 / 4096 | 联网配置 |
| onenet / mqtt_task | 无绑定 | 2 / 6144，3 / 6144 | 联网配置，MQTT 在线条件满足后启动 |
| weighing / servo / dispense / feeding | 无绑定 | 各 3 / 4096 | 历史有条件路径，H01 均关闭 |
| environment / console_repl | 无绑定 | 各 2 / 4096 | 历史有条件路径，H01 均关闭 |
| usb_debug | 无绑定 | 4 / 4096 | 可选 JPEG 传输，三份验证配置均关闭 |
| main / esp_timer | 0 | 1 / 3584，22 / 3584 | IDF，main 返回后退出 |
| IDLE0/1 / Tmr Svc | 每核 / 无绑定 | 0 / 1536，1 / 2048 | FreeRTOS |
| sys_evt / tcpip | 0 / 无绑定 | 20 / 2304，18 / 3072 | 联网配置 |
| IPC / Wi-Fi 库任务 | IPC 每核，Wi-Fi 配置核 0 | IPC 初始优先级 24 / 1280，允许跟随调用者优先级。Wi-Fi 库实际优先级/栈未直接核实 | IDF 内部，板端任务清单 NOT TESTED |

摄像头的帧指针队列深度 1，ISR 事件队列深度按 DMA 半缓冲个数计算，最少 1。PSRAM DMA 关闭，摄像头单帧分配在 PSRAM，DMA staging buffer（配置上限 32,768 B）和 DMA 描述符用 `MALLOC_CAP_DMA`。视觉每帧顺序用同一份解码 RGB888，固定检测结果上限 20，模型和图像实际堆占用待实测。可选 USB JPEG 动态队列深度 1，另有发送中的帧，PSRAM JPEG 副本及 Base64 临时缓冲，TX 4096 B。STA 与 OneNET 各 12 个静态事件槽，OneNET 单报文重组 4097 B，序列化 1536 B，最多 4 项待应用确认。MQTT 动态缓冲 RX 1024 / TX 1536 B、outbox 限额 4096 B，另有 TLS、JSON、Wi-Fi、lwIP 等动态分配。历史 HX711 动态请求队列深度 4，稳定窗默认 8（最大 16）。旧 OLED 单帧 1024 B。旧 servo 固定 4 个普通槽及优先请求槽，dispense 单事务，feeding 固定请求和管理槽。H01 新增任务、队列和显示缓冲均为 0。

`MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT` 所报内部堆包含部分 DMA-capable 区域，两类能力范围有交集。应分别报告 free、历史 min 和 largest，不把这些统计相加。S14R 历史实机的握手前内部 free 74,883 B、在线后 47,107 B、最低 3,859 B、最大连续块 9,728 B、PSRAM free 6,579,512 B、Vision/Cloud 最低栈余量 2948/1372 B、约 2.174 FPS。H01 动态资源及 DMA 专项指标 **NOT TESTED**。

### 出粮和 OneNET

沿用 `PETFEEDER_OLED/SHT40/HX711/SERVO/DISPENSE`，其中 DISPENSE 为闭环开关。新增 `PETFEEDER_BAT_ADC_A/B`。Kconfig 无提示的板级权限在 H01 固定关闭，板级头另拒绝任何强行启用的外围或出粮宏。旧片段可保留为历史记录。H01 固件不编译 servo、dispense、feeding 执行任务及两个维护控制台。公开入口 `servo::request`、`dispense::request` 和 `feeding::request` 返回 Disabled，私有租约/业务适配端口没有链接的实现。自动、手动、远程与 Scheduled 来源均被拒绝，Scheduled 仅为源码枚举。没有已实现的定时计划任务。

OneNET 保留 MQTT 3.1.1 / OneJSON、`mqttstls.heclouds.com:8883`、嵌入官方专用 CA、固定验证名称 `OneNET MQTTS`、名称和有效期检查，传输仅 TLS。保留 19 个属性、`device_fault` 与 `feeding_result` 两个事件、`feed_once` 与 `cancel_feed` 两个同步服务。正确格式的请求在安全模式返回拒绝（403/status 2）。S12 去重、可信 UTC、NVS 每日预算与冷却逻辑保留，旧账本及云端水位未清除。H06 再实现粮仓减重为主、猫碗增重为辅助的闭环。 [实际模型及参数](onenet_model.md)

## 构建与回滚

| 构建 | 镜像 .bin B | 静态 DIRAM B | 对照 |
|---|---:|---:|---|
| 历史 S14 默认（留存） | 2,898,528 | 123,251 | 视觉，网络关闭 |
| H01 历史 | 2,898,640 | 123,251 | 相对 S14 默认 +112 B，DIRAM +0 B |
| H01 V1.4 外设关闭 | 2,898,656 | 123,251 | 相对 H01 历史 +16 B，DIRAM +0 B |
| S14R 安全联网（留存） | 3,580,624 | 183,979 | 见历史实机报告 |
| H01 V1.4 安全联网 | 3,580,752 | 183,979 | 相对 S14R +128 B，DIRAM +0 B，factory 余 0x465CB0 |

三个应用镜像、分区一致性、依赖锁及链接检查均通过。V1.4 联网版相对 S14R 的生效配置只新增 V1.4 profile 选择。主机 CTest 10/10、物模型 2/2。14 个禁止宏经 Kconfig 覆盖测试均未生效，分别强制定义时均在编译期被拒绝。联网 ELF 内嵌 CA 字节与本地官方 PEM 一致，固定名称离线校验通过。证据见 [历史构建](../logs/h01-historical.log)、[V1.4 安全构建](../logs/h01-v14-safe.log)、[V1.4 联网构建](../logs/h01-v14-cloud.log)、[主机测试](../logs/h01-host.log) 与 [配置、符号和回滚校验](../logs/h01-audit.log)。

从 `firmware/petfeeder` 运行，三种组合分别使用独立目录。

| 目录 | SDKCONFIG_DEFAULTS |
|---|---|
| `build/h01-historical` | `sdkconfig.defaults` |
| `build/h01-v14-safe` | `sdkconfig.defaults;sdkconfig.carrier_v14` |
| `build/h01-v14-cloud` | `sdkconfig.defaults;sdkconfig.carrier_v14;sdkconfig.network;sdkconfig.network_monitor;sdkconfig.onenet` |

```bash
source /home/aipss/esp/esp-idf/export.sh
build=build/h01-v14-cloud
defaults='sdkconfig.defaults;sdkconfig.carrier_v14;sdkconfig.network;sdkconfig.network_monitor;sdkconfig.onenet'
idf.py -B "$build" -D "SDKCONFIG=$build/sdkconfig" -D "SDKCONFIG_DEFAULTS=$defaults" -D CCACHE_ENABLE=0 reconfigure
cmake --build "$build" --parallel 5
idf.py -B "$build" size
```

历史 profile 是旧映射的 H01 安全重建。回滚到已验收的 S14R 短测固件时，从正式固件目录先运行 `sha256sum -c ../../logs/h00-baseline/s14r.sha256`。需要恢复实机时，先核对板卡身份、独占串口和供电，由宿主机使用该目录原有的 `flash_args` 和 `esptool` 写入原产物，保留 NVS，不重新构建原目录。源码回滚先将 `logs/h00-baseline/source.tar` 解到临时目录并对照 `changes.diff`，只恢复需要的路径，同时处理 H01 新增文件，防止覆盖后续修改。原工作区的 `.git` 是空目录，无可读取提交或状态。回滚归档排除私有头及含凭证的固件镜像，原 S14R 私有构建目录原地保留。

## 实物验证与 H02 交接

本阶段没有可访问的 USB 串口节点。GPIO 电平、SERVO_EN 硬件关断、外围、电池 ADC、USB 实机下载/调试、动态内存和 H01 联网均为 **NOT TESTED**。S14R 的核心联网短测 PASS 和整体验收 PARTIAL 独立保留，热点断开与恢复上报仍待有界复测。

H02 先确认实物为 128×64 SSD1309 I2C 单屏，取得 V1.4 原理图或测得 GPIO41/42 连通性、JTAG 路由和上拉。确认后接 SDA→41、SCL→42、GND→共地，VCC 按模块规格且总线拉至 3.3 V。第二屏留空，舵机电源物理断开。H02 独立构建，从 V1.4 安全版仅放行这一块 SSD1309，核对实测 7 位地址并验证初始化、显示、画面刷新、相机并行及原生 USB 文本。先用 H01 安全镜像做启动基线，H02 约定有限帧数或超时，收集 I2C 空闲电平、波形、屏显和任务资源日志。其余候选外围及出粮继续关闭。

## H02 资源增量

H01 基线表保留。H02 独立屏幕构建增加单屏 I2C0 设备槽（GPIO41/42、100 kHz），复用优先级 2、4096 B 既有外设任务，栈上一个 1024 B 图形缓冲。GPIO48 和旧外围仍关闭。详见 [H02 审计与实机验证](ssd1309_h02.md)。
