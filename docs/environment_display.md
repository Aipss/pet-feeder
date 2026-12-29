# SHT40 温湿度与 OLED 状态首页

## 接线与启用

外围总线使用 I2C 控制器 0，SDA 为 GPIO1（G1），SCL 为 GPIO14（G14），速率 100 kHz。一个 SHT40 与一个 OLED 的 SDA、SCL 分别并联，模块与主控共地。

| 模块 | 初始 7 位地址 | 接线前确认 |
|---|---|---|
| SHT40 | `0x44` | 实际模块型号、地址和供电范围 |
| I2C OLED | `0x3C`，可选 `0x3D` | 候选为带内部升压的 SSD1306 128×64 模块。核对芯片、分辨率、接口和供电 |

核对模块的实际 VCC、GND、SDA、SCL 丝印顺序，以及 3.3 V 电源的可用电流。总线上拉接至 3.3 V，核对模块板载上拉接到哪条电源以及并联后的等效阻值。OLED 地址只能确认 I2C 应答，控制器型号需查实物资料。若为 SH1106 或不同尺寸，需要调整 OLED 驱动。第二个传感器和第二个屏幕暂缓接入。

确认硬件后，从项目根目录构建。默认变体关闭所有外围选项。

```bash
source /home/aipss/esp/esp-idf/export.sh
cd firmware/petfeeder
idf.py -B build/i2c -D SDKCONFIG=build/i2c/sdkconfig \
  -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.i2c' build size
```

`menuconfig` 中的 **PetFeeder peripheral I2C** 提供总线、SHT40 和 OLED 开关以及地址、采样、过期和刷新参数。混合变体将 `sdkconfig.hx711` 加入 `SDKCONFIG_DEFAULTS` 列表，称重仍有独立开关。接线后，启用的固件在注册设备前只探测该设备配置的地址，单次探测超时 50 ms。根据 UART0 日志核对应答、温湿度有效状态及屏幕实际画面。优先单模块验证，再验证两模块与摄像头共存。

## 环境接口与任务

锁定的 esp32-camera 2.2.0 在 ESP-IDF v5.5.4 选择 `sccb-ng.c` 和控制器 1。外围也用新版 Master Bus/Device API，并对摄像头的驱动类型和控制器做编译检查。IDF 旧 I2C 驱动存在启动时的新旧驱动冲突检查。两控制器的软件资源已核对，板端共存待实测。

外围任务优先级 2、栈 4096 B，按设备维护就绪和故障状态。普通命令与读取设 50 ms 超时，整帧数据传输设 150 ms 超时。ESP-IDF v5.5.4 同步传输可能用同一错误码表示 NACK 与超时，任务以一次有界目标地址探测辅助区分持续故障。OLED 失败后间隔 3 s 重试，SHT40 按自己的采样周期重试，两者同时超时会记录共享总线故障。SHT40 转换期间没有在途 I2C 事务，任务优先收取到期测量，再执行 OLED 刷新。快照锁只用于按值复制。

SHT40 默认每 2000 ms 发送 `0xFD`，命令完成后至少等待 10 ms，再读取同一次测量的 6 字节。温度和湿度各验证一次 CRC-8（多项式 `0x31`、初值 `0xFF`），相对湿度限制至 0～100%。加热器保持关闭。[Sensirion SHT4x 数据手册](https://sensirion.com/media/documents/33FD6951/662A593A/HT_DS_Datasheet_SHT4x.pdf)

`system_state::read_environment()` 返回 `EnvironmentState` 的线程安全副本，包含温度、湿度、原始值、本地单调采样时间、连续错误数和故障原因。默认 6000 ms 过期。传输或 CRC 错误立即清除 `valid`，最近成功值保留供诊断。读取端需先检查 `valid`。

## 首页与离线预览

首页显示视觉状态、食盆克重、粮仓克重和温湿度，默认在刷新完成后间隔 1000 ms。使用水平寻址，128×64 framebuffer 为 1024 字节，一次整帧传输在线路上约 93 ms。以 `OFF`、`UNCAL`、`STALE`、`ERR`、`--` 或 `OVR` 表示不可用项与数值溢出。[Solomon Systech SSD1306 数据手册](https://soldered.com/productdata/2022/03/Soldered_SSD1306_datasheet.pdf#page=30)

首页使用 5×7 ASCII。工作区未找到汉字取模教程。16×16 字模接口接受 32 字节，依次为上、下两页，每页 16 列从左至右，字节最低位对应页内最上方像素。其他工具导出的字模需按其位序转换。软件测试用不对称点验证方向和边缘裁切。

离线预览由主机测试调用正式 framebuffer 渲染函数生成，输入是测试快照。板端首页读取实际系统状态。[128×64 PBM](../logs/s09_home.pbm) · [4 倍 PNG](../logs/s09_home.png)

## V1.4 SSD1309 单屏

以上为历史 S09 SSD1306 与 I2C SHT40 路径。V1.4 的单屏许可、SSD1309 初始化、接线和实机步骤见 [H02 单屏验收](ssd1309_h02.md)。
