# S06 正式 ESP32-S3 视觉固件

正式工程位于 [firmware/petfeeder](../firmware/petfeeder/README.md)。ESP-IDF v5.5.4、ESP-DL 3.3.15、CatDetect 0.3.1、DogDetect 0.2.1、esp32-camera 2.2.0。沿用双模型的 224×224 默认模型编号 0 和 Flash rodata。实验工程继续作为板端对照。

| 组件 | 责任 |
|---|---|
| `board` | OV3660 引脚与 QVGA 参数，S07 外围候选及资源冲突检查 |
| `camera` | 摄像头初始化，驱动帧归还及 RGB888 解码缓冲区释放 |
| `vision_core` | 可在主机独立测试的 S04 ROI 和 S05 状态机 |
| `vision` | 单一视觉任务持有两个模型，使用同一 RGB888 顺序推理，按模型来源区分猫狗，发布状态 |
| `system_state` | 发布和查询按值复制的视觉、双路重量、环境、舵机、出粮、喂食、网络、时间及云端快照，查询时检查过期 |
| `peripheral_i2c` | 默认关闭的控制器 0 总线、SHT40 采样及 SSD1306 状态首页 |
| `servo` | 默认关闭的 LEDC 挡板任务、逻辑位置、超时保护及 NVS 配置 |
| `dispense` | 默认关闭的单次双路重量闭环、取消、结果及安全终止 |
| `feeding` | 默认关闭的统一请求、自动到访、可信时间与持久化额度仲裁 |
| `network` | 默认关闭的 Wi-Fi STA、IPv4 状态及重连 |
| `time_service` | 默认关闭的 SNTP 生命周期、UTC 同步年龄及时间异常保护 |
| `onenet` | 默认关闭的单客户端 MQTT/TLS、OneJSON、上报确认统计、远程命令 NVS 水位和 S12 适配 |
| `hx711` | 默认关闭的双路称重任务、协议、滤波、显式校准与 NVS |
| `debug_transport` | 可选 S01 USB 任务，有界队列、JPEG 副本所有权及发送 |
| `main` | 启动任务并记录初始化错误 |

## 接口和时间

- `evaluate_roi(const Detection*, size_t, int width, int height, const RoiConfig&)` 返回 `RoiFrameResult`。默认半开 ROI `[0,160,320,240]`，置信度、重叠和面积比例下限为 0.6、0.2、0.0。检测框为 ESP-DL 闭区间，先加 1 再裁切。使用 double 比较，等于阈值通过，须有实际交集。合法空帧有效，全坏非空帧无效。C++ 处理模型原始 float 分数并提升为 double。USB 仍按 S01 输出四位小数，主机回放使用这个量化值，阈值附近可能与端侧原始分数得到不同结果。
- `VisionStateTracker::update(roi, frame_id, captured_ms, now_ms)`、`tick(now_ms)`、`reset()` 支持注入时间。默认完整 5 帧至少 3 正确认、连续 5 负退出、2000 ms 过期。窗口容量上限 32，超限或非法配置返回 UNKNOWN/`InvalidConfig`。同启动内 uint32 模差规则与 S05 一致。设备重启由进程生命周期重置 tracker，USB `boot_id` 只标记调试流。状态输出区分单帧标志、稳定存在信号、有效性、计数和原因。
- `system_state::read_vision()` 返回 `VisionSnapshot`，调用方每次使用前读取新值。摄像头 2.2.0 的 `cam_hal.c` 在启动采集时用 `esp_timer_get_time()` 填充帧时间戳。采集、双模型推理完成及帧发布三个时间独立记录，统一成启动以来的整毫秒。过期查询保留原帧的时间供诊断。过期以采集时间为准，达到超时时限的迟到结果无法恢复有效状态。
- 发布和查询共用一个短临界区，只处理时钟、固定容量状态和快照复制。采集、解码、推理和 USB 均在锁外。若视觉任务阻塞或停止更新，其他任务仍可在查询时把旧状态转为 UNKNOWN。采集、解码及可检测的异常结果会主动失效。ESP-DL 的两次 `run()` 返回结果列表，接口没有独立推理状态码。

## 任务和资源

视觉任务优先级 5，栈 6144 B，未绑定 CPU 核心，轮末等待 200 ms。栈设置从基线 3584 B 主任务起算，预留结果缓冲与新增调用空间。UART0 在首帧及每 20 帧记录 `stack_min`，板端余量留待实测。每个模型 NMS 上限 10 个结果，推理输出用容量 20 的值数组。

开启 USB 时增加优先级 4、4096 B 栈的发送任务。队列深度 1，正在发送的帧另占一个位置。视觉任务零等待入队，队列满则丢调试帧。JPEG 在归还摄像头帧前复制，检测结果按值进入同一队列项。S01 的 LF 帧边界、字段、4 KiB TX 缓冲、1 KiB 写块和 500 ms 入队期限均沿用。Base64 编码和整个发送过程在 USB 任务完成。协议的堆字段在发送前采样，可能同时计入视觉任务处理下一帧时的分配。UART0 日志与 USB 数据分离。关闭配置后无应用 USB 发送任务、JPEG 副本或 Base64 缓冲分配。

双路 HX711 由独立的优先级 3 任务管理，每次分别检查两路就绪状态，使用独立重量快照锁。驱动和 UART0 校准入口可分别配置。详见[双路 HX711](hx711.md)。

外围 I2C 由一个优先级 2 的任务维护，SHT40 与 OLED 可独立启用。任务无锁等待传感器转换，优先读取测量后再刷新 OLED。环境快照使用独立锁。见[环境与显示](environment_display.md)。

舵机任务独占 LEDC 通道，快照与硬件操作分别处理。优先请求可清空普通动作队列。UART0 维护入口与 HX711 命令共享 REPL。见[舵机与机械标定](servo.md)。

单次出粮任务只读重量及舵机快照，独占普通舵机请求并核对执行票据。急停、撤销使能和关闭仍经优先入口。详见[定量出粮](dispense.md)。

统一业务任务持久化预留后经专用接口请求 S11，摄像头状态只参与自动触发。生产默认无可信时间。启用网络和时间服务后由 SNTP 有效性提供 UTC 回调，S12 仍独立审核账本。见[统一喂食](feeding.md)和[网络与时间](network_time.md)。

## S07 硬件资源交接

| 资源 | 当前占用 |
|---|---|
| OV3660 | XCLK GPIO15、SDA GPIO4、SCL GPIO5、D0–D7 GPIO11/9/8/10/12/18/17/16、VSYNC GPIO6、HREF GPIO7、PCLK GPIO13，PWDN/RESET 未接 |
| 摄像头驱动 | SCCB 控制器 1，LEDC timer 0 / channel 0 配置字段，S3 实际以 LCD_CAM 产生 20 MHz XCLK，QVGA JPEG quality 12，单 PSRAM 帧缓冲，`CAMERA_GRAB_WHEN_EMPTY` |
| 主机接口 | 原生 USB Serial/JTAG GPIO19/20，UART0 默认 TX GPIO43 / RX GPIO44 |
| 存储 | 16 MiB Quad Flash，QIO 80 MHz，8 MiB Octal PSRAM 80 MHz，CPU 240 MHz，factory 位于 0x10000、容量 0x7D0000 |

S07 的候选分配及接线条件见[硬件资源与候选接线](hardware_pinout.md)。视觉 `PRESENT` 只通过快照供后续业务读取。

## 编译统计

| ESP-IDF v5.5.4 | 应用镜像 B | 静态 DIRAM B | 其中 .data / .bss B | 其中 IRAM .text B |
|---|---:|---:|---:|---:|
| USB 关闭 | 2,878,752 | 121,515 | 23,432 / 18,752 | 78,303 |
| USB 开启 | 2,889,856 | 125,371 | 23,432 / 18,776 | 82,135 |

两种配置均通过链接、镜像校验和 factory 分区检查，剩余约 65%。USB 开启的应用镜像比历史双模型基线 2,901,103 B 小 11,247 B，比 S01 的 2,907,664 B 小 17,808 B。组件告警来自锁定的 ESP-DL 上游源码，正式工程源码无编译告警。DIRAM 为链接统计，运行时任务栈、模型堆和摄像头分配仍需实测。 [主机测试](../logs/s06_host_tests.log) · [依赖与镜像审计](../logs/s06_build_audit.log) · [USB 关 size](../logs/s06_size_off.log) · [USB 开 size](../logs/s06_size_on.log)

## S14 云端接口

`system_state::read_cloud()` 返回按值副本。OneNET 自有任务只在 S13 IPv4 和可信 UTC 上线后连接，启用后由有界事件和报文缓冲驱动。接收线程只入队，JSON、NVS 和发送工作在独立任务。远程操作只调用 S12 `feeding::request()` / `feeding::cancel()`，同步回复与业务终态分开。控制台、时序和资源见 [接入说明](onenet.md) 与 [物模型协议](onenet_model.md)。
