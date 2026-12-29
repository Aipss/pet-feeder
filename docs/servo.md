# MG996R 挡板控制与机械标定

## 供电、连接与启用

沿用 GPIO21（G21）作为 PWM，LEDC 低速 Timer 1 / Channel 1，XTAL 40 MHz，50 Hz、20 ms 周期、14 位。摄像头仍通过 LCD_CAM 产生 XCLK。占空比按微秒四舍五入，1 count 约为 1.22 μs。首次明确使能时才初始化 LEDC，以 0 占空比配置并停在低电平。1000～2000 μs 是软件控制边界，实际安全行程要单独标定。

核对实物是否为位置控制型 MG996R、供电范围、线序和 PWM 输入门限。5 V、至少 3 A 的独立稳压支路可作初步方案，按实物负载核对峰值电流和压降。舵机和主控共地，舵机大电流走独立回路。禁止从 ESP32 3V3 供电、让大电流经过主控板，或将标称 7.4 V 电池直接接入舵机或板端 5V。接入信号前核实 3.3 V PWM 门限。型号规格以实物资料为准。[TowerPro MG996R 资料](https://towerpro.com.tw/product/mg996r/)

默认关闭驱动与 UART0 维护入口。硬件核查后，从正式项目根目录构建带维护命令的变体。

```bash
source /home/aipss/esp/esp-idf/export.sh
cd firmware/petfeeder
idf.py -B build/gate -D SDKCONFIG=build/gate/sdkconfig \
  -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.servo;sdkconfig.servo_console' build
```

`sdkconfig.servo` 只开启驱动，`sdkconfig.servo_console` 另开本地入口。两个选项也可在 `menuconfig` 的 **PetFeeder servo** 菜单设置。若同时开启 HX711 命令，两者共享同一个 UART0 控制台（115200、8N1）。

## 后续现场标定

1. 先保持舵机断开。在 GPIO21 与 GND 上检查上电静默。用 `servo maintenance` 进入本地维护，再用 `servo pulse US` 检验一次限时 PWM，核对周期、实际脉宽及停止后的低电平。1500 μs 仅是可手动选择的参考测试值。授权 10 秒内有效，每次只允许一段最长 500 ms 的 PWM，随后回到未使能状态。
2. 用户确认供电、线序、机械风险后，将舵机与挡板脱开，在人工监护下逐次试有限行程。每次脉冲前重新执行 `servo maintenance`。避免夹伤、冲撞和堵转。已有有效配置时，维护脉宽还受其最小、最大值限制。
3. 根据实测行程确定三个脉宽。在停 PWM、未使能且退出维护时执行 `servo configure CLOSED PARTIAL OPEN`，参数填实际测得的微秒值。也可同时指定 `MIN MAX MOVE_MS TIMEOUT_MS MAX_OPEN_MS`。部分开启必须严格落在关和开之间，允许反向安装。默认预计动作 700 ms、动作超时 1200 ms、最大开启 3000 ms。这些是初始软件参数，最大开启可调整至 5000 ms 以内。
4. 执行 `servo status`，确认配置有效。保存到 NVS 命名空间 `servo_gate` 的 v1 配置可跨启动加载。配置后仍需显式 `servo arm`。先验证 `servo close`，再在无粮、有人监护的条件下分别验证 `servo partial`、`servo open`、`servo disarm`、`servo stop` 和超时路径。先观察运动方向、估算时间和机械行程，再核对断电后的挡板状态。

## 状态和 S11 接口

- 从任务上下文调用 `servo::request(Command)`，使用 `Arm`、`Disarm`、`MoveClosed`、`MovePartial`、`MoveOpen`、`StopPwm`、`ClearFault`。返回 `Ok` 表示已入队。独立优先级 3 任务处理 4 个普通队列位置和 1 个优先请求位置，`StopPwm` 优先于 `Disarm`，再优先于 `MoveClosed`。优先动作会清除积压的普通请求。
- 通过 `system_state::read_servo()` 读取按值快照。使用已处理计数、最后结果、故障、目标及动作时间，判断异步请求是否处理。使用更新时戳检查任务活性。动作预计完成只来自单调时钟，`physical_position_verified` 始终为 false。
- 开启计时从第一次 OPEN 或 PARTIAL 指令开始，重复指令及二者切换均不续期。达到上限或检测到动作超时后，撤销使能，尝试输出关闭目标，等预计动作完成后停 PWM 并保留故障。关闭失败转为未知位置并尽力停 PWM，保留最初故障原因。检查现场后以 `servo clear` 清故障，再显式使能。
- 正常关闭在预计完成后停 PWM。撤销使能时，已知开启目标且配置与驱动可用，则尝试关闭后停 PWM。显式停止直接撤销使能、停止信号并将位置置为未知。停止信号时舵机仍由独立电源供电，挡板位置及保持力取决于实物。若停止失败，状态标记 PWM 输出未知，软件尝试断开外设信号并把 GPIO 拉低。

S11 可使用上述逻辑命令和快照，板端仍需验证电源、PWM 波形、真实机械位置和闭合可靠性。实际出粮准确率及 2 g 指标需独立验收。
