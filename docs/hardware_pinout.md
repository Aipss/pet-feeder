2026-12-20 [F 正式标定](h04b.md) 沿用 E 最终 PCB 全部映射。原生 USB Serial/JTAG GPIO19/20 复用日志和重量命令，UART0 不接标定命令。NVS 0xA000 长 20 KiB，仅 hx_deploy_f 的 hopper、bowl。舵机保持物理断电。

2026-12-20 [E 原始采样](h04a.md) 仅开放 3V3_HX 经 U12 TMUX1511（PER_READY）的 H5 粮仓 DT40/SCK21、H4 碗 DT47/SCK14。OLED I2C0 41/42 0x3C，ROOM UART1 RX38、TANK UART2 RX39。EN1/PWM2 不驱动，48 不配置，ADS1115 关闭。见 logs/h04-pads.log。

**2026-12-16 最终 PCB 以 [Deploy 资源表](deploy_h02r_h03a.md) 为准。GPIO1 为 SERVO_EN，GPIO48 空闲，禁止内部电池 ADC。以下历史接线仅供回溯。**

# GOOUUU ESP32-S3-CAM 硬件资源与候选接线

板端编号按 [GOOUUU 引脚图](reference/ESP32S3CAM-Pin.jpg)中 GPIO 和排针丝印读取。摄像头引脚有历史实机证据，正式工程的占用由 [board](../firmware/petfeeder/components/board/board.hpp)、[camera.cpp](../firmware/petfeeder/components/camera/camera.cpp)、ESP-IDF v5.5.4 生成的 sdkconfig 和锁定的 esp32-camera 2.2.0 源码核对。外围分配均为候选，板卡走线、电气兼容性及外围模块均待实物核查。

## 已占用及保留

| 资源 | 分配与依据 |
|---|---|
| OV3660 控制 | SIOD GPIO4、SIOC GPIO5、VSYNC GPIO6、HREF GPIO7、XCLK GPIO15（20 MHz）、PCLK GPIO13。PWDN、RESET 均为 −1（未接） |
| OV3660 数据 | D7…D0 依次为 GPIO16、17、18、12、10、8、9、11，与图中 CAM_Y9…Y2 对应 |
| 摄像头 SCCB | GPIO4/5 传入有效引脚时，`esp_camera.c` 调用 `SCCB_Init`，`sccb-ng.c` 通过 `CONFIG_SCCB_HARDWARE_I2C_PORT1=y` 选择控制器 1，100 kHz。Kconfig 由编译检查约束 |
| 摄像头 XCLK | 应用保留 LEDC Timer 0、Channel 0 配置字段。锁定版 `esp_camera.c` 在 S3 跳过 LEDC 输出初始化，`target/esp32s3/ll_cam.c` 将 LCD_CAM CAM_CLK 路由至 GPIO15 |
| 原生 USB / UART0 | GPIO19/20 保留给 USB Serial/JTAG，GPIO43/TX0、GPIO44/RX0 保留给 UART0 日志。图中 USB 正负标注与 IDF v5.5.4 `soc/usb_pins.h` 相反（片内 PHY 为 GPIO19 D−、GPIO20 D+），沿用板载 USB 接口 |
| 存储 / 未引出 | GPIO26～34 不分配给外围，GPIO35～37 留给 Octal PSRAM。GPIO22～25 同样无可用排针。正式配置为 16 MiB Flash、Octal PSRAM，沿用 S06 存储配置 |
| 启动 / 板载灯 | GPIO0、3、45、46 为启动配置相关脚，GPIO2 为板载 LED，GPIO48 为板载 WS2812 |

已检查正式工程 `main`、`components` 及摄像头组件的资源初始化路径。USB 调试应用任务默认关闭，UART0 使用默认引脚，默认无板载 SD、外部 GPIO JTAG、外围 I2C、HX711 或舵机初始化。S09 的 SHT40 与 SSD1306 候选配置可独立启用，见[环境与显示](environment_display.md)。HX711 的显式启用方式见[双路 HX711](hx711.md)。

## 候选接线

| 用途 | 板端排针 | 模块端及条件 |
|---|---|---|
| 外围 I2C SDA、SCL | GPIO1（G1）、GPIO14（G14） | SHT40 与 OLED 的 SDA、SCL 并联，控制器 0，初始 100 kHz |
| 食盆 HX711 SCK、DOUT | GPIO41（G41）、GPIO42（G42） | SCK/PD_SCK 从主控输出，DT/DOUT 从模块输出。两脚分别复用 MTDI、MTMS |
| 粮仓 HX711 SCK、DOUT | GPIO38（G38）、GPIO39（G39） | SCK/PD_SCK、DT/DOUT。GPIO38 复用 SD_CMD，GPIO39 复用 SD_CLK / MTCK |
| MG996R PWM | GPIO21（G21） | 模块 PWM 信号，LEDC 低速 Timer 1、Channel 1，XTAL 40 MHz，50 Hz / 14 位，默认关闭 |
| 备用 | GPIO47（G47） | 留空 |
| SD_DATA / MTDO | GPIO40（G40） | 留空，仍受 SD 与外部 GPIO JTAG 复用条件约束 |

使用 GPIO38～42 中的候选线时，板载 SD 停用且卡槽保持空置，外部 GPIO JTAG 停用，eFuse 保持原状。引脚图确认 GPIO38～40 与卡槽关联，空槽仍可能有板载上拉、串阻和支路负载。上电接入模块前核对板卡版本、断电连通性及板载电阻网络，确认供电后核对空闲电平与信号方向，尤其是 GPIO39 的 DOUT 和 GPIO38 的 SCK。外部 JTAG 须核对 GPIO3 启动绑带及板卡现有路由状态，确认对应 GPIO 已可作为普通 IO。当前缺少板级原理图与电气测量证据，两路 HX711 均为条件性分配。

SHT40 与 I2C OLED 各启用一个作为 S09 默认计划。SHT40 常见 7 位地址为 `0x44`，OLED 常见 `0x3C` 或 `0x3D`。核对实物控制器、接口和地址后，只有总线地址互异才考虑第二个模块。同地址模块在这条总线上无法独立寻址，默认保留一个。OV3660 的历史地址 `0x3C` 位于独立 SCCB 控制器 1。

S10 采用 LEDC 低速 XTAL 时钟，40 MHz 在 50 Hz、14 位下所需分频约为 48.83。摄像头 LCD_CAM 与 LEDC 独立。舵机 GPIO 在明确使能前保持未初始化。实物脉宽、机械开合和供电条件见[舵机与机械标定](servo.md)。

## 电源与实物交接

- I2C 上拉接 ESP32 兼容的 3.3 V 逻辑电源。核对 SHT40/OLED 模块 VCC、板载上拉接到哪条电源及并联等效阻值，确保 SDA/SCL 拉高时为 3.3 V 兼容电平。确认 OLED 控制器、接口及供电额定值。
- HX711 两组模块各接共地，SCK 输入门限和 DT 输出高电平都须兼容 3.3 V。原始清单写有 `SCK/TX`、`DT/RX`。S08 先核对实物丝印、芯片和接口资料，确认是标准 HX711 的 PD_SCK / DOUT，再确定模块供电、信号方向和接线。若为带控制器的串口称重模块，先复核接口及 GPIO 规划。
- MG996R 使用独立稳压供电，供电电压以实物规格为准，稳压器和布线须覆盖启动及堵转峰值电流。主控与舵机共地，核对 3.3 V PWM 输入门限。禁止从主控 3V3 取舵机电源。
- 原始清单写有两节 18650 和“7.4V 2000mA”。串并联方式、单节和整组容量、充放电保护、串联均衡及稳压模块规格均待确认。禁止将标称 7.4 V 电池直接接入板端 5V 或 3V3。
- 外部电源与 USB 同时连接前，核对板上 VBUS/5V 路径及电源隔离，避免外部稳压源和 USB VBUS 互相反灌。确认前只使用一路主控供电；舵机电源单独稳压并与主控共地。

HX711 驱动已完成 S08 软件验证，接线和电气核查仍待实物确认。S09 已验证驱动与首页软件，I2C 模块及通信待实物确认。S10 核对 PWM、电源及机械行程。

## Carrier Board V1.4
上文是 S07～S10 历史分配。V1.4 候选及 H01 安全构建见 [H00/H01 审计](carrier_v14_h00_h01.md)。

H02 单屏软件仅在显式测试许可下占用 I2C0、GPIO41/42，100 kHz。地址限制为 0x3C/0x3D，原生 USB 保留。MTDI/MTMS 实际支路和上拉待测，V1.4 映射保持候选。见 [H02 接线](ssd1309_h02.md)。
