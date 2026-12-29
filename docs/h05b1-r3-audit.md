# R1 / R2 GPIO 证据与 R3 诊断审核

## 结论与故障边界

**没有发现 R1→R2 改变 GPIO1/2 初始化配置的源码证据。** 两者对 GPIO1 都是预写低、推挽输出和数字输入同时使能。R2 去掉驱动调用过程，写低后的第一次输入读取更紧邻写指令。两版还有调度、USB 所有权、心跳校验、状态与日志差异，不能把整机变化归结为单一时序差异，也不能据此判定误报。没有现场 IO_MUX、锁存、外部波形或驱动能力读数证明两个运行现场完全相同。

[002012 原始日志](../logs/H05-B1-PWR-R2-20261223-002012-016142.log) 第 44、58 行记录 59212091 → 59721054 µs，软件窗口 508.963 ms，11/11 有效、gap 58.211 ms，主机无写超时。high_read=1，low_read=0，gpio_readback_fault。at_us=59721070 对应另一次报告快照。16 µs 只描述两个软件时间点，既没有标记写沿，也没有标记电平越过阈值的时刻。后续读低不能排除瞬态、配置问题或外部反向驱动。LED3 未亮是另一个待查问题，见[电源链路](h05b1-r3-power.md)。无电压反馈，保持 rail=unknown。

## 已核对的构建与源码

以封存 ZIP、对应 ELF/BIN、构建目录的 sdkconfig、compile_commands.json、CMakeCache 和 R2 前后源码快照交叉复核。[旧版哈希](../logs/r3-audit-id.log) 对上 [H05-B1-PWR](../logs/h05p.sha256) 与 [R2](../logs/r2.sha256)。R1 为主机修订，固件为 deploy-H05-B1-PWR。完整 R2 差异见 [r2.diff](../logs/r2.diff)，[本轮审计摘录](../logs/r3-source-audit.log) 含历次文件对比及本地 IDF 文件摘要。历史快照来源为本机工作副本，缺少可供核对的 Git 提交。以对应封存机器码为运行实现依据。

- 主入口 main/app_main.cpp 在启动外围任务前调用 bench::initialize()。board/board.hpp 的 deploy 固定 en=1、pwm=2。仅 power_only.cpp（R1）或 usb_r2.cpp（R2/R3）编入 servo 组件。未发现 Deploy 启用路径的其他 GPIO1 写入者。历史 bench、inhibit、舵机、投喂、网络与云启动路径均未选入。无法由 app ELF 保证 ROM、上电瞬态或实物外部电路状态。
- [sdkconfig 对比](../logs/r3-config.diff) 的实际差异是取消 USB 辅助控制台，启用专用 USB、关闭 DRY。GPIO_CTRL_FUNC_IN_IRAM、CPU0、100 Hz 保持。R3 对 R2 真实版只增加 PF_R3_DIAG，DRY 再启用 PF_R2_DRY。H04 同一工作负载，未更改 OLED、Vision、SHT40、双 HX711 算法、参数格式或 NVS 命名空间 hx_deploy_f。
- 两版 initialize 预置 GPIO1 LOW 后用清零的 gpio_config_t 配置 mask=2、mode=3，再用 mask=4、mode=1 打开 GPIO2 下拉。IDF v5.5.4 的 [gpio.c](https://github.com/espressif/esp-idf/blob/v5.5.4/components/esp_driver_gpio/src/gpio.c) 约 214–255、347–442 行，以及本地 [gpio_ll.h](https://github.com/espressif/esp-idf/blob/v5.5.4/components/hal/esp32s3/include/hal/gpio_ll.h) 约 292–355、523–527 行是依据。gpio_config 将 RTC 引脚交回数字功能，启用输入，关闭开漏，选择 GPIO 功能 1。GPIO1 上下拉都关闭，OUT_SEL 写 256，ENABLE.bit1=1，反相位关闭。此时矩阵选择 GPIO_OUT 与 GPIO_ENABLE，无须将 GPIO1 的 OEN_SEL 强制为 1。GPIO2 由软件控制 OE 且禁用输出，OEN_SEL=1、OEN_INV=0、IE=1、PD=1、PU=0。参见 [ESP32-S3 TRM 第 6 章](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf#page=508)。
- 没有显式设置驱动能力、重新解除 hold 或切换为 RTC 输出。驱动能力由现有 FUN_DRV 决定。S3 的 GPIO1/2 对应 TOUCH_PAD1/2，见本地 soc/esp32s3/rtc_io_periph.c、esp_driver_gpio/src/rtc_io.c、esp_hw_support/port/esp32s3/io_mux.c。R3 检查 RTC_CNTL_PAD_HOLD 与 PWC 强制 hold 位，在 SENS_IOMUX_CLK_EN 打开时读取 RTC MUX_SEL。门控时 rtc_valid=0，rtc1/2 为占位，不能由零值证明 RTC 实际路由。查询不打开时钟、不写 IO_MUX、不清 hold。配置检查不覆盖所有芯片内部状态。

## 指令与保护路径

|版本|关键机器码及解释|
|---|---|
|[R1](../logs/r3-audit-R1.asm)|tick 0x4037bb60。gpio_set_level 0x40380670，GPIO1 高写基址 +8，低分支从 0x40380700 解码，0x4038070e 写基址 +12。gpio_get_level 0x403805cc 从 +60 读 GPIO_IN 并移位取 bit1。函数返回及下一次调用、取上下文、判断分支均占用指令。有效 GPIO1 常量走 IRAM 正常路径，非法参数分支可达日志及 flash 字符串，不能泛化为任意参数均 ISR 安全。|
|[R2](../logs/r3-audit-R2.asm)|tick 0x4037bb20。示例 0x4037bb94 写 0x6000400c 的 bit1，0x4037bb96 memw，0x4037bb99 读 0x6000403c。W1TC 只清指定锁存位，GPIO_IN 为数字输入，R2 未另取 OUT。|
|[R3](../logs/H05-B1-PWR-R3-gpio.asm) 与 [DRY](../logs/H05-B1-PWR-R3-DRY-gpio.asm)|tick 分别 0x4037bb44、0x4037bb40。真实版示例 0x4037bbba W1TC，0x4037bbbf 输入，0x4037bbc4 锁存 0x60004004，各访问由 memw 分隔，0x4037bbd2 再调用时钟。DRY 的 bench 代码无 W1TS，真实版仅人工 GO 分支引用 0x60004008。通用 IDF 其他引脚驱动仍在镜像中。|

[编译器对 volatile 的顺序保证](https://gcc.gnu.org/onlinedocs/gcc/Xtensa-Options.html) 与这几份反汇编一致。memw 排序不提供 pad 稳定等待或外部电压确认。没有据此加入延时、换成普通驱动 API、放宽首读或重做 USB。指令间隔没有换算为物理时间。

独立 CPU0 tick 检查绝对 deadline、lease，检查到期即清锁存，读回后在同一临界区使 token、deadline、lease 失效。正常授权 15 s 一次有效，心跳 130 ms，心跳只更新 lease，真实软件截止上限 1980 ms，关断后冷却至少 2 s。100 Hz 只给出检查粒度，不能承诺实际电源精确在截止时刻关断。tick 仅调用 IRAM 计时与跨核临界区进出函数，锁、guard 和静态快照在内部 RAM。注册的任务态 shutdown() 回调位于 flash（DRY 0x42136ae4、真实版 0x42136ad4），只作正常重启时的补充，不能当作断电或 cache 关闭时的独立保护。正常任务不持此锁做 USB I/O、格式化、NVS 或队列等待。TX 堵塞不会让关断等待写入或主机回执。CPU 停顿、中断屏蔽、锁异常、掉电或器件失效仍可能破坏保证，必须保留独立物理断电。

## R3 观察机制与解释限制

- 当次关断首次读取后，在后续 4 次 CPU0 tick 各观察一次。无延时循环，采样窗口不续期，首读异常立即锁存，窗口未完成或故障时禁止再授权。GPIO 配置异常、锁存异常、重新读高、持续高、延迟低与立即低可区分。input_bits/latch_bits 及首次时间按五次正式观察计，额外实时 status、STOP 不计入这五次。短于采样间隔的变化可能漏掉，persistent_high 仅表示这五次均读高。持续安全检查可在窗口后继续发现异常。
- 首次实体输入或锁存高会在记录后再次写低，守护检查仍见高时也会重申 LOW。retries 与重复请求 extra_off 分开，后续读低不覆盖首次结果。模拟仅叠加到 DRY 观察数据，first_physical、实时 raw_in 和实际锁存保持独立。首次关断过程的 trigger 与故障 reason 分列，普通 STOP 不改首因。
- 当前原始快照 raw_in/out/oe 对应 IN/OUT/ENABLE，mux1/2、route1/2、pin1、hold、pwc、rtc1/2 为原始十进制寄存器值。低位 bit1 对应 GPIO1、bit2 对应 GPIO2。GPIO1 的 gpio_function、gpio_matrix_output、gpio_hold、drive_strength 分别为 MCU_SEL、OUT_SEL、单脚或全局强制保持位、FUN_DRV 编码。output_enable 是 ENABLE 位，须与 config_ok、路由、hold 合看。实时快照为顺序读，不代表关断首样本，也不能表示模拟电压。
- R2 power.py 的 parse 在 fault 抛出异常，receive 外层随即退出。固件原 off 在 fault 返回 false，已写低仍映射成 denied，low_seen 也可能被覆盖。R3 保留原客户端调度与发送逻辑，按 R3 目标严格解帧，把故障变为禁止授权的状态。独立读线程继续接收。STOP/off 的执行、低读回、锁存和轨压四项独立。首帧可能 pending，客户端用有界只读查询取得后续记录。没有运行时清锁接口。

## 资源与复核

|指标|DRY|封存真实版|
|---|---:|---:|
|R2 → R3 静态 DIRAM，B|157055 → 162927|157119 → 162919|
|增加，B|5872|5800|
|剩余静态地址空间，B|178833|178841|
|R3 应用 BIN，B|2988656|2989520|
|tick 代码，B|3645|3633|

未增任务及任务栈。RX 3584 B、优先级 6、CPU0，TX 5120 B、优先级 5、无固定核。tick 函数栈帧从 32 到 192 B，ISR 配置栈 1536 B，未获 R3 实机最低余量。guard 112→184 B，6 槽控制队列含控制块 760→1576 B，新增 TX 静态帧 1952 B 取代原局部帧 832 B。USB RX/TX 仍各 2048 B，单一驱动、单读单写，4 槽称重、8 槽日志队列不变。更长帧可能增加 TX 压力。lost、trunc、tx_fail 等继续统计，不能继承 R2 的板端通信验收。

[构建 DRY](../logs/r3-H05-B1-PWR-R3-DRY-build.log) · [构建真实版](../logs/r3-H05-B1-PWR-R3-build.log) · [安全符号及清单](../logs/r3-elf.log) · [SHA256](../logs/r3.sha256) · [历史校验](../logs/r3-hash-check.log) · [完整差异](../logs/r3.diff)。实际 flash_args 为 DIO、80 MHz、16 MB，0x0 bootloader、0x9000 分区表、0x10000 应用。NVS 0xA000 长 0x5000 不在写入区。未访问实机，没有验证实板掉电保持。

[47 项 CTest](../logs/r3-native.log) 含全部既有 21 项及两种配置各 13 项新增场景。[物模型 2 项及旧 PTY](../logs/r3-legacy-pty.log)、[R3 故障回放](../logs/r3-fault.log)、[R3 PTY 长测](../logs/r3-pty-long.log) 及[解包客户端复测](../logs/r3-packaged-pty.log)均通过。长测含三轮 full、一轮 low，各 60 秒，以及原七项通信故障和三种独立首读注入。PTY 使用 C++ 模拟 GPIO 和显式推进时钟，未模拟完整 H04 硬件负载、真实 100 Hz 调度、USB FIFO、Windows CDC 或实际电压。R3 现场 USB、实际堆栈、A/B 两项电气问题和 B1 后续档位均未验收。仅交付[Windows 交接说明](h05b1-r3.md)，不放行实测。
