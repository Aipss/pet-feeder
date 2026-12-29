# 项目动态状态

**2026-12-29 · Git 整理完成，待确认提交**　项目根目录统一管理固件、工具与文档，沿用 main 和 pet/main（da2770a）。[目录说明](../README.md) · 本地核验记录 `logs/git-setup/`。迁移已暂存，未提交、未推送。原仓库备份在 `logs/git-setup/original.git`。ACT04 实机限制不变。

**最新 2026-12-29 · ACT04 软件离线通过，实机 BLOCKED**　[电气判据、复位与软件交接](act04.md) · [Windows 操作](../tools/act04/README.md)。真实驱动包 PetFeeder-ACT04-SERVO-HOLD.zip 已生成，未签发运动许可。7.99 V 未定性，需独立记录 U4.2 对 U4.1 的启停轨压。B、舵机保持拔离。本轮无上电、烧录、重试授权。ACT03 首读异常与 reset=4 记录保留。

**历史 2026-12-29 · ACT03 B1 HOLD**　[现场复核](act03-result.md)。表显 0.00 → 5.12 → 短暂 7.99 → 0 V，无录像。停止带电测试，先核对断电测点与反馈网络。

**历史 2026-12-29 · ACT03**　[放行范围](act03.md)。用户已确认 ACT02C LED3 全程暗。仅 PetFeeder-ACT03-B1.zip RELEASED，同板空载直流电压测量，MG996R 拔离，U4 仅固定电压表，单次 1000 ms 目标。B 可手拔。SERVO REVIEW-HOLD，未实测。

**历史 2026-12-29 · ACT02C 回传**　[PAD 数字实测 PASS](act02c-result.md)。5/5，1500.225 µs，50 Hz，fault=0。原单次许可已用，LED3 观察待补。B1 和 SERVO REVIEW-HOLD。

**历史 2026-12-29 · ACT02C**　[交付和现场边界](act02c.md)。仅 PetFeeder-ACT02C-PAD-R1.zip RELEASED，原板电池 B、MG996R 物理拔离且 U4 空，接受换版复位后 app-only 写入一次，人工单次复测。旧故障记录与标记保留。新实测 NOT TESTED，B1 和 SERVO REVIEW-HOLD。

**历史 2026-12-29 · ACT02B 现场 FAIL**　[实测与 R1](act02b-result.md)。原许可已用，4/5 个完整脉冲，通信正常，故障保留。PAD-R1 仅离线 SOFTWARE PASS，REVIEW-HOLD。禁止重试，B 和舵机保持拔离。

**历史 2026-12-29 · ACT02B**　[审核和复现](act02b.md) · [现场手册](../tools/act02b/README.md)。仅新包 PetFeeder-ACT02B.zip RELEASED，限同板 B 和 MG996R 全程拔离、人工接受换版复位并执行一次 GPIO2 PAD 捕获。ACT02A 已用，旧故障保留。B1 及 SERVO 均 REVIEW-HOLD。三版构建及离线审核通过，新包 Windows 和硬件采集 NOT TESTED。[只读回放](../dist/act02b/DEMO-01-ACT02B.html) 使用碗增重主反馈、仓减重交叉核对。无真实动作、无真实出粮结论。

**2026-12-28 · ACT02A CLIENT2 已执行**　[现场结论](act02a-result.md)。一次 GO，106.694 ms，首次 IN=1 OUT=0，安全重写一次，p0–p3、后续四次 tick 及 STOP 回执均低。故障锁存，SHUTDOWN_UNCONFIRMED。原单次许可已用尽，不复位、不重试、不清锁。B 和舵机保持拔离，B1 HOLD，B2 BLOCKED。

**2026-12-28 · ACT02A 回传**　[实测复核及新客户端](act02a-field.md)。Windows 烧录及状态回读有证据。三次 once 仅发 status，因旧客户端误判历史日志失败计数，在申请授权前终止。没有 CCOUNT。只更换 PetFeeder-ACT02A-GPIO-CLIENT2.zip，不重刷、不清锁、不改标记。新工具 SOFTWARE PASS，真实联调待验。仅原同板、B 电池和舵机全程拔离的单次隔离诊断有效，B1 HOLD，B2 BLOCKED。

**2026-12-27 · ACTUATOR-02A**　[审核与现场清单](actuator02.md) · [Windows 操作](../tools/actuator02/windows/README.md)。用户报告五点均 0 V，BATTERY_B_STATIC_ISOLATION PASS。仅新包 PetFeeder-ACT02-GPIO-DIAG.zip RELEASED，限同板、电池 B 和 MG996R 全程拔离、人工一次 GPIO1 100 ms 软件目标。使用前接受换版复位会丢失原 RAM 锁存，保留 R3 故障归档与 B1-500.used。构建、反汇编、26 项 R3 回归与 13 项解包自测 SOFTWARE PASS。现场烧录及 GPIO 未测。B1 HOLD、B2 BLOCKED。片上 PWM 捕获独立链接通过，未启用。下一步仅收集单次隔离证据。旧包不放行。

**2026-12-27 · ACTUATOR-01**　[上翻挡板、Windows 离线包与最少测点](actuator01.md)。RELEASED 仅限离线演示及模板。GPIO-DIAG / PWM-HOLD 两个独立 ESP-IDF 5.5.4 候选 BUILD PASS，封存，实机授权关闭。47 项既有 CTest、新增诊断、PWM、20 项 Python 和 14 个模拟场景 SOFTWARE PASS。主机模型按粮仓减重反馈，真实挡板默认 UNKNOWN。当前 B1 HOLD、B2 BLOCKED，不接舵机、不烧录、不复位清锁、不再使用 CLIENT2。下一步仅审查 B 已隔离、主控现有供电不变时的静态电压和模组支路。证据 [audit](../logs/actuator01/audit.txt)、[模拟记录](../logs/actuator01/SIM-results.csv)、[包摘要](../logs/actuator01/packages.txt)。

**2026-12-27 · DEMO-01**　[上位机与三分钟演示手册](demo01.md)。优先 dist/windows_demo/PetFeeder-DEMO-01.zip 内 offline.html 和 start.bat。六份真实记录解析、Firefox 离线回放、PTY、HTTP 处理器、模拟决策与人工转移计算通过。证据见 dist/demo/evidence。独立 F/H04 SENSE 仅完成构建与静态核对。Windows 本地服务、COM17、实机预览、双环境数值和人工移粮待验。B1 HOLD，B2 BLOCKED，电池 B 和 MG996R 保持物理断开。冻结 GPIO 研究，不新增授权。

**2026-12-26**　[GPIO1 调查](h05b1-gpio-readback-investigation.md) 确认先读 IN 后读 OUT，根因待证。[隔离诊断设计](h05b1-gpio-diag-design.md) HOLD。关断首读 FAIL，B1 HOLD，B2 BLOCKED。电池 B 和 MG996R 保持断开，禁止再使能。

历史快照（2026-12-16）。S00～S14 历史验收为 PASS。S07 为规划及软件验收，S08～S14 为软件验收。正式项目根目录为 `/mnt/data/aipss/PetFeeder`，历史实机结果见 [THISFOLDER.md](../THISFOLDER.md)。

- 用户已完成最终 Deploy Board PCB 的焊接和外设连接。H6 断开、H7/H8 接通，ESP32 通过 USB 连接 Windows。H02 B/C 的实机验收与 H02R/H03-A 最终 PCB 软件交付见下表。称重校准、舵机及实际喂食仍待后续阶段。

- 工作区根目录无 Git 元数据，暂无法提供仓库级 diff。根目录已有 AGENTS.md，未发现子级 AGENTS.md。
- 历史四个实验工程均曾生成 ESP32-S3 应用镜像。正式工程锁定 ESP-DL 3.3.15、CatDetect 0.3.1、DogDetect 0.2.1（双模型工程）、esp32-camera 2.2.0（摄像头工程）。
- ESP-IDF v5.5.4 在临时副本重新编译 camera_pet_debug 成功，应用镜像 2,901,472 B，分区尺寸检查、镜像校验和依赖锁对比通过。见 [构建日志](../logs/s00_camera_pet_debug_build.log)和[检查日志](../logs/s00_workspace_checks.log)。
- S01 确认目标 ESP32-S3 rev0.2 位于 `/dev/ttyACM0`，烧录前完成 16 MiB Flash 备份。当前运行 S01 USB 调试应用，仅写入 0x10000 应用区域。镜像 2,907,664 B，esptool 写入校验通过。
- `petdebug` Python 3.10.22 已验证导入 opencv-python 5.1.0.95、numpy 2.2.6、pyserial 3.5。见 [锁定依赖](../tools/vision_debugger/requirements.txt)。
- USB 实测 30 个有效包（均为空检测），0 损坏、0 缺号、0 重启、无串口错误。16.133 s，2.156 FPS。保存 3 组 320×240 JPEG/JSON。关闭接收端 3 s 后，同一启动继续出帧，解析器跳过残包。详情见 [接收日志](../logs/s01_usb.json)和[协议与恢复命令](usb_transport.md)。
- S02R 按用户决定改用 Headless 作为 S02 验收路径，GUI 和桌面交互可选。历史样本、合成框及伪串口回归通过。用户确认宿主机 Headless 采集短测通过，工作区未定位到该短测的独立日志。见[工具说明](../tools/vision_debugger/README.md)。
- S03 已核验宿主机长测。1000 个连续有效帧，2.123 FPS，首帧前 3 个截断包，无缺号、乱序、重复、重启或串口错误。11 猫正、9 狗正出现在逐帧元数据，间隔保存的 4 幅图均为空检测。内存趋势见审计，停读恢复引用同版固件的 S01 实机短测。物理拔插及场景准确率待补。见[性能测试](vision_benchmark.md)。
- 用户暂定 ROI 为主视、猫头高度、QVGA 下三分之一，半开坐标 [0,160,320,240]，归一化 [0,2/3,1,1]。独立[示例配置](../tools/vision_debugger/roi_example.json)已验证可加载，S04 单帧判断已完成，阈值为 0.6/0.2/0.0，实景标定留待整机测试。见[算法与 S05 输入](roi_algorithm.md)。
- 真实场景准确率、更多正检测图像、实景标定和物理 USB 拔插在最终整机测试补验。
- 后续待补齐老师对视觉验收口径的确认、实物接线与供电资料、平台联调权限。整机指标见[验收矩阵](acceptance_matrix.md)，资料见[文档索引](README.md)。
- 状态定义为 TODO / IN_PROGRESS / PASS / BLOCKED / PARTIAL。PASS 表示相应模块有验收证据。

| 会话 | 状态 | 证据/阻塞 |
|---|---|---|
| S00 项目初始化与上下文整理 | PASS | 隔离构建、镜像校验、忽略规则测试通过，已补齐索引和验收矩阵 |
| S01 USB 图像传输 | PASS | 目标镜像已实烧，30 个有效包，0 损坏，2.156 FPS |
| S02 Linux 视觉调试工具 | PASS | 用户确认宿主机 Headless 短测通过，S02R 软件验证通过 |
| S03 视觉稳定性测试 | PASS | 已核验宿主机实测报告和 S01 同版固件停读恢复，物理拔插另行待验 |
| S04 单帧 ROI 判断 | PASS | 确定性单测、Headless 离线冒烟及软件回归通过 |
| S05 宠物状态识别 | PASS | 28 项状态单测、18 项前置回归与 Headless 离线冒烟通过。见 [算法与移植交接](vision_state_algorithm.md) |
| S06 正式固件架构 | PASS | S04/S05 C++ 移植，原生及跨语言测试通过，USB 开关两版编译通过。板端运行待实测。见 [正式架构](architecture.md) |
| S07 GPIO 与硬件资源分配 | PASS | 板级资源静态检查、S04/S05 C++ 回归及正式固件编译通过。SD/JTAG 复用、电平和供电待实物核查。见[硬件资源](hardware_pinout.md) |
| S08 HX711 双路称重 | PASS | 协议与重量主机测试及 HX711 开关构建通过。默认关闭实机 GPIO。接口、电气、ADC、NVS 板端恢复与实物校准待验。见[称重与校准](hx711.md) |
| S09 SHT40 与 OLED | PASS | 新版 I2C、SHT40 CRC 和快照、SSD1306 首页、离线预览与五种构建通过。默认关闭外围 GPIO。实机通信与显示待验证。见[环境与显示](environment_display.md) |
| S10 MG996R 舵机控制 | PASS | LEDC、机械配置、超时、关闭优先、模拟后端和四种构建通过。实际供电、PWM 波形、机械行程和真实闭合待验证。见[舵机与机械标定](servo.md) |
| S11 定量出粮闭环控制 | PASS | 双路反馈、舵机控制权、关闭与预算保护的模拟测试通过。默认关闭，三种构建通过。物理出粮及精度待整机验证。见[定量出粮](dispense.md) |
| S12 自动喂食状态机 | PASS | 统一请求、到访、保守预留及结算、可信时间与重启恢复通过模拟。默认关闭，生产时间源与实机待验证。见[统一喂食](feeding.md) |
| S13 Wi-Fi 与时间同步 | PASS | STA、重连、SNTP、UTC 异常及 S12 接入通过主机与编译验证。S14R 已补实际联网、同步及动态内存测量。见[Wi-Fi 与 UTC](network_time.md) |
| S14 OneNET MQTT | PASS（软件） | TLS、OneJSON、应用层确认及 S12 远程审核入口通过主机测试和五种构建。用户已确认物模型成功导入。S14R 已补真实 TLS 和短测上报，最终上传指标及请求延迟待验。见 [接入](onenet.md) · [物模型](onenet_model.md) |
| S14R 首次板端联网 | PASS | 联网短测 PASS。固定名称 TLS、MQTT 鉴权及应用层确认 12/12，视觉持续，无异常重启或分配失败。热点重连由 H02 C 联网版补证，MQTT 恢复由用户确认。见 [实测与 SRAM 风险](onenet_board_test.md) |
| S15 JPEG 抓拍上传 | TODO | — |
| S16 定时喂食与持久化 | TODO | — |
| S17 微信小程序 | TODO | — |
| S18 整机集成与稳定性 | TODO | — |
| S19 项目验收与技术文档 | TODO | — |
| H00 板级资源审计及回滚基线 | PASS（软件审计） | 源码、锁定依赖、生效配置、分区及资源表已审计。空 .git 无可用元数据，已建 SHA256 基线及文本差异。板级候选 UNVERIFIED。 |
| H01 安全板级适配 | PASS（软件） / NOT TESTED（实机） | 三个独立构建、10/10 CTest、2/2 物模型和配置拒绝验证通过。无可访问 USB 串口。GPIO、电源关断、外围、实机联网及动态内存待测。见 [H00/H01 报告](carrier_v14_h00_h01.md)。 |
| H02 SSD1309 单屏 | PASS | B 版实屏与视觉共存。C 版 OLED、视觉、联网及热点恢复通过。见 [H02 实机验收](ssd1309_h02.md)。 |
| H02R + H03-A 最终 PCB | B 双路采集 PASS | 两路各 120 帧，OLED 0x3C 就绪。显示恢复、电气及联网待验。见 [交接与烧录](deploy_h02r_h03a.md) |

H03-B 双路 UART 温湿度为软件 PASS。14/14 主机通过，ESP-IDF v5.5.4 D 版构建通过，镜像 2,926,256 B。B1 双路首次有效帧已由用户确认。 [协议、构建及验收](environment_uart_h03b.md)

H03-B D 的 Windows 烧录包已生成并通过解包散列校验，板端验收仍待实测。

H03-B1 接收诊断版主机 14/14、ESP-IDF D 构建通过。用户已确认两路首次各 18 B、parsed=1、bad=0。持续更新与恢复待测。 [诊断字段](environment_uart_h03b.md)

H03-C Deploy SSD1309 双栏页已通过主机及 D 版构建，Windows 包已校验。最终显示、双 UART 更新及共存动态资源待板端验证。 [预览与验收](oled_h03c.md)

2026-12-20 Windows 采集修复。A/B/C 包已同步，固件未变。COM17 复位重连及同名日志另存待 Windows 验证。

2026-12-20 [H03-C 正式双栏](oled_h03c.md) 软件 PASS。15/15，初版 0cbed5caa 实屏、双路持续更新和视觉共存 PASS。栈仅余 188 B，已生成扩栈版 D.zip（36760d275）。扩栈及单路恢复实机 NOT TESTED。

2026-12-20 [最终验收与交接](h04a.md) 覆盖旧待测状态。D 36760d275 核心、扩栈、TANK 隔离、双路及 OLED 恢复 PASS，ROOM 反向 NOT TESTED。E 双 HX 原始采样软件 PASS，实机 NOT TESTED，BLOCKED 等待 Windows COM17 和供电隔离验证。

2026-12-20 H04-A E 实测 FAIL，验收 BLOCKED。grep -aE 'rst:|ELF file|hx_raw:|SSD1309|uart_env:' logs/H04-E.log 按启动段复核，5 次 USB_UART_CHIP_RESET，ELF d62a41994。双 HX 无有效样本，末段 67.771 s 各 fault=165、timeout=0，OLED NACK，两路环境无有效帧，Vision 至 frame=140。优先核对整板外设供电及 PER_READY。无法据此判定断线恢复、载荷响应或串扰。未改固件。Git 不可用，差异 logs/h04-review.diff。下次仅复核 E 正常供电连续日志。

2026-12-20 H04-A 补充核对。用户确认电池接通、OLED 和温湿度正常，仅插拔 HX711 SCK/DT。E 未标定重量占位符合设计。按 ESP-ROM 分段复查 logs/H04-E.log，末段 61.001 s 两路 parsed=0，64.761 s OLED valid=0，67.771 s 双 HX n=0。此前 FAIL 限于该日志，现场与文件对应关系待核，撤回公共供电优先判断。验收 BLOCKED，先核对 capture.ps1 的 Saved 文件及稳定连接时段。无固件改动，差异追加 logs/h04-review.diff。

2026-12-20 用户目录仅 H04-E.log（65370 B，18:25:20），与本地文件名及大小一致，无另存证据。复核 tools/deploy/capture.ps1 的 150 秒重连逻辑，复位原因未定。待 COM17 全接线、不主动复位的同步观察。未改固件，差异 logs/h04-review.diff。

2026-12-20 E 静态复测 FAIL，硬件验收 BLOCKED。更新后的 logs/H04-E.log 46799 B 替代旧文件。Python 按 ESP-ROM 分段，见 logs/h04-static-summary.txt。一次明确 USB_UART_CHIP_RESET 后 E d62a41994 至 144.971 s，双路各 143 条全无效，n=0/timeout=0/fault=357，HX 栈余 1600 B。环境 28/28 无效，OLED NACK，Vision frame=300。约 400 ms 一次故障符合协议错误退避，未确认电平或根因。下一步核对 COM17 与实屏是否同板同次启动。未改固件，Git 元数据缺失，差异 logs/h04-static.diff。

2026-12-20 用户最新观察为 ESP32 上电正常、OLED 熄灭，符合 logs/H04-E.log 中 1.511 s SSD1309 NACK，熄灭时刻未定。grep 复核启动时序。优先核对外设供电与 PER_READY，根因未定，H04-A BLOCKED。未改固件，差异追加 logs/h04-static.diff。

2026-12-20 用户确认修复 OLED GND 后屏幕与温湿度恢复，HX711 模块、GND、3V3 已检查正常，仍报告无响应。sha256sum logs/H04-E.log 仍为 88319f9e…，无修复后采样证据。grep 复核 logs/deploy-nets.log 与 hx711.cpp，H04-A BLOCKED，下一步核对新 hx_raw 计数，必要时检查 U12 两侧 SCK/DT。未改固件，Git 不可用，差异 logs/h04-ground.diff。

2026-12-20 OLED GND 修复后 E 复测。Python 按 ESP-ROM 分段统计 logs/H04-E.log（58630 B，cdf8ec03…），见 logs/h04-ground-summary.txt。两次 USB_UART_CHIP_RESET，末段至 147.081 s。OLED、环境、视觉共存 PASS，ROOM/TANK 各 141 帧 bad=0，Vision 320，Internal min 86559 B。HX 原始采样 FAIL，145 次汇总粮仓仅 2 次有效快照，n=184 fault=213，单窗最大跨度 14655424。碗 n=0 fault=362。两路 timeout=0。根因未定，验收 BLOCKED，下一步优先核查 H4/H5 与 U12 两侧 SCK/DT，区分协议与饱和错误。未改固件，Git 不可用，差异 logs/h04-ground-review.diff。

2026-12-20 交换两 HX711 后 E 版双路持续原始采样 PASS，覆盖此前静态失败结论。sha256sum、Python 按 ESP-ROM 分段核对 logs/h04-swap-56ce58e4.log，见 logs/h04-swap-summary.txt。两次 USB_UART_CHIP_RESET，末段 OLED 1.508 s NACK，4.618 s 恢复，5.538 s 起双路均有效至 147.098 s，各连续 142 条有效汇总。H5 TANK 1670 样本，11.76 SPS，启动 timeout=3；H4 BOWL 1540 样本，10.85 SPS，启动 fault=7。之后无新增错误。速率按首末有效汇总 Δn/Δus 计算。环境各 136 帧 bad=0，Vision 320。未定位原故障，启动一致性、独立加载、卸载恢复、串扰及电气验证待测，H04-A 整体验收未完成。保持现接线，不进入标定。Git 不可用，差异 logs/h04-swap.diff。未改固件。

2026-12-20 E 版双路连续采样 PASS。sha256sum、Python 按 ESP-ROM 分段并计算每秒 raw 快照中位数，见 logs/h04-load-0da515f0.log 和 logs/h04-load-summary.txt（区间秒左闭右开）。排除复位前残段，末段两路各 144/144 有效，1693/1562 样本，11.76/10.85 SPS，均零超时零故障。约 75 s TANK −15136、BOWL −26.5，约 103 s BOWL +15107.5、TANK −177。可见独立阶跃，未确认操作顺序和空载基准，不能判定物理映射、回零或机械串扰验收。待用户确认动作，未标定、未改固件。Git 不可用，差异 logs/h04-load.diff。

2026-12-20 用户确认起初双侧有载，清空后猫碗 40 g、移除并转移至粮仓、卸载、双空、最后仅碗未知载荷。sha256sum、grep/awk 对照 logs/h04-load-0da515f0.log 与 logs/h04-load-summary.txt，按复位后秒数重建。9–21 s 双空、24–40 s 碗 40 g、46–73 s 仓 40 g、78–101 s 双空、约 103 s 后仅碗未知。相对首段双空 BOWL +16118，TANK +15098；第二段双空相对首段 TANK −94、BOWL −194.5 码。约 75 s 是仓卸载，103 s 是碗未知加载，纠正此前可能同时加载的推测。H04-A 本轮映射、载荷响应及近似回零定性 PASS。未见同量级串扰，121 s 空仓另有小阶跃，定量串扰及电气时序未验证。未估重、标定或改固件，Git 不可用，差异 logs/h04-align.diff。

## 2026-12-20 H04-B 正式标定版 F

H04-A 核心实测 PASS，原故障原因未定，取消 H04-A1 诊断。精确电气时序和定量机械串扰 NOT TESTED。F 软件 PASS，固件 ELF 836953f76，见 [操作手册](h04b.md) 与 dist/windows_flash/F.zip。新增独立去皮、标定、NVS、USB 命令和重量发布，复用原 OLED 布局。A～E 原包哈希复核不变。硬件 NOT TESTED / BLOCKED，当前无 ESP32 串口，等待 Windows COM17 人工标准载荷、显示、掉电恢复与资源实测。未进入下一模块。

2026-12-20 F 实机回传。Python 正则与 grep 对照 logs/H04-F-20261220-{224214-801478,225210-479887}.log，见 logs/h04b-field-summary.txt。串口去皮、重标、拒绝保护、运行时保存读回与故障失效恢复 PASS。最终 hopper zero=-539983 scale=405.24 rev6，bowl zero=461099 scale=386.43 rev10。1684–1834 s OLED、环境及双 HX 先后失效恢复，原因待确认。末尾 Vision 4780，internal min 75915 B，OLED/视觉/称重/写入栈余 1056/2956/2604/2476 B。两次采集 uptime 延续，不能证明重启恢复。F 与 E 原始符号及灵敏度对应关系互换，须确认实际加载侧和载荷。OLED 实屏、独立精度及完整断电恢复待验收。保留现有参数，不自动去皮。无固件修改，Git 元数据不可用，差异 logs/h04b-field.diff。

2026-12-20 [H05-A](h05a.md) 软件准备 PASS，硬件 BLOCKED。以用户确认已实机验收的 F 为正式基线，改装连续旋转 MG996R 中位未知。H05-A 只置低 GPIO1，GPIO2 保留，定时器无输出通道。未烧录、上电或投喂。等待人工审核及下一阶段指令。

2026-12-21 [H05-B 台架版](h05b.md) 软件交付 PASS，B1–B4 实机 BLOCKED。H05-A 已保留 F 功能，正式版仍为 F。H05-B 单次 USB 人工授权和心跳，默认 EN 低，无自动、远程或定时喂食。DIRAM 143895 B，17/17 CTest，2/2 物模型。独立 dist/windows_flash/H05-B.zip，摘要 logs/h05b.sha256，H05-A/F 回滚包通过复核。未烧录，等待人工 B1 记录。停止区间、方向、速度和断电状态均未知。

2026-12-21 H05-B 回传 logs/H05-B.log 第 63、79 行确认 ELF 前缀 319d6d44b 与启动时 off、EN=0。仅启动锁闭读回已确认，未见 B1 命令回执或电压测量。B1 待证，暂停 B2–B4。复位前双路称重异常计数待查。

2026-12-21 [H05-B1-PWR](h05b1-power.md) 独立 GPIO1 电源诊断软件 PASS，B1 电气验收 BLOCKED。dist/windows_flash/H05-B1-PWR.zip，ELF 7069969a1，18/18 CTest、2/2 物模型、USB PTY 和回滚校验通过。GPIO2 下拉输入，最终 ELF 无 LEDC，旧台架命令未链接。未烧录、接舵机或驱动 GPIO。仅等待人工 B1 电压、时间和关断记录，禁止进入 B2。

2026-12-22 H05-B1-PWR 回传 8 文件，见 logs/h05p-field-summary.txt。两次 GPIO1 高、低读回成立，2000 ms 请求于 300.973 ms 报 lost，500 ms 请求于 9.790 ms 收到 manual 回执，无 done。电源轨未知，B1 未通过，暂停 B2。优先查断联判定、心跳时序及客户端退出原因。

2026-12-22 补证。500 ms 试验在 Windows 写心跳时 SerialTimeoutException，客户端 finally 发 off，GPIO1 窗口 9.790 ms。用户观察 LED3 短亮，PCB 经 R31 接 5V_SERVO。未测电压。仅更新电脑端 H05-B1-PWR-client-r1.zip，心跳与 GO 错开并记录发送异常。离线通过，Windows 待复测。2000 ms 的 lost 仍待区分。B1 BLOCKED。

2026-12-22 23:16 H05-B1-PWR R1 实测仍 BLOCKED。新增 5 个日志，状态查询为关，4 次使能全部出现 Windows 心跳写超时，0 次 done。两次 lost，一次 off 也超时且关断未确认，一次 manual。见 [时序核对](../logs/h05p-r1-field.txt)。暂停反复带电试验，未放行 B1/B2。需优先观察板端 USB 收包、调度间隔及失联来源，保留保护上限。

2026-12-22 H05-B1-PWR-R2 软件交付 PASS，Windows COM17 USB 和 B1 电气均 BLOCKED。优先使用 [DRY 交接](h05b1-r2.md) 与 [收发审计](h05b1-r2-audit.md)。独立 USB RX/TX、称重有界分流、序号与首因诊断、DRY 编译隔离。21/21 CTest、四轮 60 s Linux PTY 和故障模拟通过，实机超时根因尚未确认。dist/windows_flash/H05-B1-PWR-R2-DRY.zip 仅供人工隔离后首轮通信验证。H05-B1-PWR-R2.zip 封存待审。未访问串口、烧录、使能、修改 NVS 或进入 B2。只等待 DRY 证据。

2026-12-22 23:48 R2-DRY Windows COM17 正常通信 A/B/C PASS。[四份回传复核](../logs/r2-field-234823.txt) full × 3、low × 1 各 60 s，共 5996/5996 有效心跳，0 写超时、0 缺号、0 应用超时，均 deadline。最大板端间隔 62.994 ms，未复现 R1 故障，根因仍未定位。套件开始前已有 84 次板端 TX 失败，套件内无新增。三轮 full 视觉、环境、称重及 OLED 任务有连续记录。hopper/bowl 版本 7/12 在可见记录内稳定，与旧 H05-B 的 6/10 不同，需核对来源和参数。下一步只收集 [DRY 故障测试](h05b1-r2.md)、屏幕观察和只读标定证据。USB 故障覆盖及 B1 电气仍 BLOCKED，不进入真实使能或 B2。

2026-12-23 00:02 R2-DRY Windows COM17 [故障套件](../logs/r2-field-000228.txt) D/E/G/H/I 七例按预期完成，主机写超时 0。两项拥塞试验均收到 29/29 拍并按期限退出，控制队列丢弃 2 条 full、5 条 status，未影响结束回执。用户确认此前版本变化来自手动标定。四组只读结果一致，hopper rev7 zero=-537613 scale=405.24，bowl rev12 zero=457542 scale=388.64。物理 USB 断开重连 F、OLED 实屏与独立掉电恢复仍待证。仅在已有独立供电且执行器物理隔离时按 [DRY 手册](h05b1-r2.md) 单独验证 F。B1 电气仍 BLOCKED，不进入真实使能或 B2。

## 2026-12-23 R2 通信归档及人工 B1 放行

**R2-DRY 正常通信和七项故障注入 PASS，封存真实版静态审核 PASS。原空载试验放行已因 00:20 回传暂停。** [Windows COM17 放行单](h05b1-r2-release.md) 取代封存包内早期仅 DRY 的阶段说明。F 物理断开重连 BLOCKED，延期至 ESP32 独立供电阶段，不为此改 PCB 跳线。H04 运行正常由用户确认。R1 超时未复现，根因未定。普通日志 TX 失败累计 1561，两套件内均未增加。故障压力下丢 2 条 full、5 条 status，关断必须独立电测。

用户确认手动标定后的当前基线如下。保持原参数，禁止改写、清除和重新标定。

| 通道 | revision | zero_offset | counts_per_gram |
|---|---:|---:|---:|
| Hopper | 7 | -537613 | 405.24 |
| Bowl | 12 | 457542 | 388.64 |

## 2026-12-23 00:20 B1 首次 500 ms 关断读回失败，暂停放行

**B1 FAIL / HOLD。独立切断执行器供电，保持 MG996R 断开，不复位清锁重试。** [七组回传](../logs/r2-field-002012.txt) 只有一次 GO。心跳 11/11，最大间隔 58.211 ms，主机写超时 0。软件记录窗口 508.963 ms，结束时 gpio_readback_fault、low_read=0，稍后生成同一帧时 GPIO1=0。后续四次状态和一次 off 仍为同一故障，low_read 已更新为 1。未证实 ENA_B 或 5V_SERVO 实际关断。分别排查执行器支路和写低后采样时序，不认定误报或硬件损坏。暂停 500/1000/2000 ms 全部实测，B2、PWM 和投喂继续锁定。

现场补证（R2 本次 500 ms）。用户确认 LED3 始终未见亮起，未测各点电压，ESP32 和其他外设正常。此前 R1 短亮观察属于另一轮。Final_1 PCB 中 LED3 经 R31 接 5V_SERVO，GPIO1 读高不能证明该轨已建立。需分别追踪使能时供电及指示支路、关断瞬间读回故障。用户确认 BAT_B 已接入、总开关已打开，电池、开关及跳线状态与 R1 完全相同，舵机始终未连接。[PCB 焊盘复核](../logs/r2-field-002012-supply.txt) 显示 SW1 共控 A、B 两路，各有独立保险及开关器件。B 路 VBAT_B、ENA_B、5V_SERVO 电压仍未知。保持物理断电，不改跳线或重新上电。

<a id="r3-delivery"></a>
## 2026-12-23 H05-B1-PWR-R3 诊断交付

**软件 PASS。实机 USB 未验证。B1 电气 FAIL / HOLD，禁止 B2。** [审计报告](h05b1-r3-audit.md) · [电源核查](h05b1-r3-power.md) · [位置图](r3-pad-map.pdf) · [空白测量表](r3-measurements.csv) · [Windows 交接](h05b1-r3.md)。两个包位于 dist/windows_flash/，H05-B1-PWR-R3-DRY.zip 为无使能诊断版，H05-B1-PWR-R3.zip 仅封存。见[哈希](../logs/r3.sha256)、[47 项回归](../logs/r3-native.log)、[解包客户端 PTY](../logs/r3-packaged-pty.log)。

R1 和 R2 初始化及目标寄存器一致，读回指令间隔不同。R2 首读异常与 LED3 未亮均待同步电测，不解释为误报、16 µs 下降时间或轨压为零。R3 分离请求、锁存、输入和外部电压，首次读回后再采四点，首异常锁存。USB 故障帧不再使 R3 客户端读线程退出。R2-DRY 正常与故障注入实机 PASS 保留，物理 USB 拔插延期。没有改变跳线、访问串口、复位、刷写、使能、接舵机、输出 PWM、投喂或变更 NVS。称重沿用人工确认 Hopper 7 / −537613 / 405.24，Bowl 12 / 457542 / 388.64，未重测。继续隔离执行器电源，保留故障，等待人工审核。

## 2026-12-23 21:59–22:16 R3-DRY 实机回传

[十组回传](h05b1-r3-field.md) 均为 COM17 DRY。三轮完整负载和一轮低日志各 60 s，5996/5996，最大间隔 63.221 ms，无缺号和主机写超时。七项通信故障注入 PASS，queue/stall 合计丢 7 条控制回复。delayed 模拟首读故障 PASS，故障后查询与重复 STOP 可用。最后一帧仍锁存 ID 3423674116。四次 DRY not ready 均止于客户端预检，stuck、rebound 实机未执行。物理 USB 拔插仍延期。

另见 221553 的 OLED 写失败及双 HX711 暂时无效，后续两路称重恢复有效，OLED 恢复待证。标定参数与人工基线一致。尚无新的真实 GPIO1、ENA_B、5V_SERVO 证据，不解除 B1 暂停，不复位清锁、不改跳线、不进入 B2。现场以此次 R3-DRY 回传为准，R2 故障保留为历史证据。

## 2026-12-24 R3 真实版单次空载诊断放行

[两轮静态测量汇总](r3-500-measurements.csv) 确认 BAT_B 到 VBAT_B 8.01 V，U7 输入 0.471 V、Q5 Gate 7.92 V，GPIO1、ENA_B、5V_SERVO 均 0 V。默认关闭及 B 路静态输入 PASS。仪表负载解释未证实。用户确认上次外围异常来自主动关开总电源，双 HX711 恢复且标定不变，OLED 实屏待确认。DRY 正常、七项通信注入和 delayed 实机 PASS，stuck 与 rebound 仅主机通过，实机未执行。物理 USB 拔插继续 BLOCKED。

[单次包](../dist/windows_flash/H05-B1-PWR-R3-500MS-ONCE.zip) 复用封存真实版三段镜像及原客户端，旧封存保持拒烧。未改固件、未重建。新入口与人工流程限制本目录一次 500 ms，固件协议范围不变。26 项主机回归、9 项离线放行测试和虚拟串口回归通过。Windows 脚本本机未运行。此次没有操作设备。真实版启动后须复核默认值和外设。R2 首读异常原因、动态电压和实际关断均待验证。首次尝试后无条件停止，保留波形、测量表、LOG、JSON 供审核。

## 2026-12-25 首次授权中止与 CLIENT2

[现场摘要和审核](client2-review.md) 记录 Windows VerifyOnly、烧录、两次真实版状态、OLED 和双 HX711 正常。原始日志仅在用户 Windows，现场摘要与模拟复现支持前导空格导致授权不匹配。无 GO 或 enabled，未执行真实使能，未见固件故障。真实版 VBAT_B 和 Q5 Gate 约 8 V，GPIO1、ENA_B 和 5V_SERVO 静态数值待补。换版前的 PASS 不代替换版后复核。

[免烧录包](../dist/windows_flash/H05-B1-PWR-R3-500MS-ONCE-CLIENT2.zip) 离线审核通过，原标记与日志保留。仅准新入口在舵机断开、具备独立断电且复核通过后人工单次 500 ms。万用表和 LED3 仅作有限观察。动态建立、实际关断、R2 首读异常根因待验证，禁止重复、延时档和 B2。

## 2026-12-26 GPIO1 首读调查与方案评估

[CLIENT2 实机回传](r3-211553.md) 使能确认，单次名额已使用。真实动态响应已观察，精确轨压和物理关断未知。R2/R3 关断首读异常再现。ELF 中 tick 和 RX 均为 W1TC、MEMW、IN、MEMW、OUT，其后取时。可选同步级与输入滤波均未启用。优先排查紧邻采样与 Q4 栅负载、PAD 传播叠加。22 µs 和 10.002 ms 均非实测下降时间。

26 项 R3 主机回归、日志重放、寄存器解码与离线模型通过。保留首异常锁存与立即安全重写。只评估独立 profile，未生成实机包。下一步仅收集无激励隔离静态证据、确认模组版本与反灌边界。断开 B 的 GPIO 转换实验同样 HOLD，不复位清锁。

## 2026-12-30 · Task 00 INTEGRATION-01A

[审计、构建、回归与交接](integration/INT01A-RESULT.md)。独立 task-00/integration 从 VIS03 081bd3b 创建。IDF v5.5.4 离线基线及无凭证联网编译探针通过，应用分别 2962672 / 3624016 B。CTest 48/48、C04 30/30、D02 27/27、W1 指定版本虚拟 6 例通过。正式 SENSE_IOT 仍缺无动作仲裁、遥测映射、恢复登记与实板 SRAM 证据，BLOCKED。FULL 未授权。未访问设备。下一轮先对接 D/C 主机端，按合入计划核对 A/B 交接。命令与日志摘要见 docs/integration/evidence/ 及结果页。

## 2026-12-30 · INT01-A 协调复核

[VIS03 调用路径、D02、C W2 及 VIS04](integration/VIS03-C04-REVIEW.md)。新增 tools/integration 只读适配、ACT06 主机边界及离线回归。CTest 48/48、D02 27/27、三种视觉模式和 A/D 模拟链通过。C d5a98e7 的 CORE/FULL 独立重建通过，FULL 未含融合。B/C 主机测试合并预演 49/49，A 2911b03 事务回归通过。用户确认产品 HTTP 查询通过，设备 MQTT 仍待恢复。正式同镜像 BLOCKED。下轮以 d5a98e7 为联网基线接入 B 独立模式，保留 C 的 USB 与 H04 所有权，禁止接入真实动作。证据见 docs/integration/evidence/coordination.txt。

## 2026-12-30 INT01-B

task-00/integration 完成四份 7946462 联合镜像、W2 统计和 Windows 候选，见 [INT01B-RESULT](integration/INT01B-RESULT.md)。主机 CTest 51/51、D02 27/27、W2 离线 8/8、物模型 2/2。执行器禁用。实装 HOLD，等待 W1 实际回执、COM17 交接与授权。建议 W1 → CORE PRIVATE 验证链路，再按回退与白名单流程验证 FULL。尚无实板、MQTT 登录或动态资源验收。

### INT01-B · ACT06-R1 FINAL 交接

2026-12-30，两份 7946462 PRIVATE 已按 A 线模板生成脱敏交接表。工作站 logs/int01b-field/W2/ACT06-R1-FINAL/ 下 redacted 为脱敏资料，originals 仅限本机受控复核。Windows 包未改变。状态均为 UNREGISTERED，未批准 ACT04 双向转换。待 W2 实装后仅为实际安装版本补充回读、启动和标定保持证据。

### VIS05 离线兼容确认

2026-12-30，7946462 固件保持 5bbca48 的 @V4、@D1 格式和端侧时间语义。B 线 014a74d 原套件 6/6，跨工具合成测试 4/4。两份 PRIVATE 与原部署 ZIP 摘要均未变。新增独立 Windows 采集附件，见 [INT01B-VIS05](integration/INT01B-VIS05.md)。CORE 不产生 @V4。实板证据待 W2。

### W2 FINAL-R3 · W1 已完成
2026-12-30，COM17 已由 D 释放。W1-R1 确认 SENSE + H05-B1-PWR-R3 引导。仅使用 [FINAL-R3](integration/INT01B-W2.md) 私有部署包。两份 APP 未变。五条路由模拟和负向测试通过，W1 现场归档已复核。电池 A 与 USB 均需连接，B 与 MG996R 保持断开。待 Windows 回执原件预检、总控现场授权及 W2 实测。

### INT01-B Presence 追加核查
2026-12-30，W1 1866 帧全部 ABSENT。三态、OneJSON 和 UNKNOWN 处理通过，见 [INT01B-PRESENCE](integration/INT01B-PRESENCE.md)。详情旧值标记补丁仅在 C 线隔离副本验证。未重建或更换 FINAL-R3。
