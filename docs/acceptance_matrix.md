# 验收矩阵

原始评分与指标见[参考路线与验收要求](reference/参考路线与验收要求.txt)。以下为 S00 盘点，整机各项均待验收。

| 项目 | 分值 | 原始验收要求 | 计划证据与现状 |
|---|---:|---|---|
| 硬件装置 | 15 | ESP32、摄像头、舵机、传感器接线与驱动 | S07 资源规划、S08 称重与 S09 环境及显示软件验收 PASS。接线、电气、其他驱动及整机实测留待对应阶段。见[板卡接线](hardware_pinout.md)和[称重校准](hx711.md) |
| 视觉识别 | 20 | 进食/非进食准确率 ≥85%，单次 ≤5 s。原路线另设训练准确率 ≥90% | S03 吞吐、S04 单帧 ROI 与 S05 多帧状态已验收。整机带标签样本、准确率及端到端识别延迟待测。现有猫狗检测与 ROI 方案需老师确认验收口径 |
| 喂食控制 | 20 | 本地自动与远程手动、舵机动作准确率 100%、出粮误差 ≤2 g。原路线另要求远程响应 ≤1 s | S10–S12、S14、S17–S19 实机称重、动作次数与端到端时间戳。待确认机械安全、供电与目标喂食量 |
| 数据上传 | 15 | 上传成功率 ≥95%，小程序可实时查看 | S14、S17–S19 发送总数、平台收件数及小程序界面证据。待提供 OneNET 与小程序联调权限 |
| 定时喂食 | 10 | 小程序可设每日多个时段，执行误差 ≤1 min | S16–S19 计划与实测时间差、重启后的执行记录 |
| 多场景 | 10 | <50 lux 与 >1000 lux 下准确率均 ≥80% | S03、S19 分组照度与标注样本，及各组准确率。待确定视觉验收口径和照度测量方法 |
| 数据记录 | 5 | 查看近 7 天喂食时间、喂食量及粮食消耗趋势 | S17–S19 用带时间与重量的数据核对记录、范围与折线图 |
| 历史相册 | 5 | 每日存储 3 次抓拍 | S15、S17–S19 核对连续日期的上传与相册记录 |

需在 S19 记录原路线与实际方案的差异，包括摄像头由上方拍摄改为主视，原每 10 s 采集要求与实时循环的差异，以及连续 3 次喂食未进食提醒是否允许以食盆重量变化作为代理。宠物进入 ROI 仅作为触发条件之一。

## S02R 视觉调试工具验收

| 项目 | 修订标准 | 当前证据 |
|---|---|---|
| Headless 视觉采集 | 真实 USB 收帧，按上限自动保存原始 JPEG、检测框与 ROI 预览、同帧 JSON 和离线拼图，配置可读，异常退出后释放串口 | 历史回放与伪串口已通过。用户确认宿主机 Headless 短测通过，S02 PASS |
| 端侧正检测 | 单独保存真实猫狗正检测帧用于核对叠加 | S03 实机元数据出现 11 猫正和 9 狗正，4 个间隔图像样本均为空，正检测图像待补 |

图形桌面、OpenCV 实时窗口、鼠标和快捷键为可选功能。整机视觉准确率指标沿用上表。

S04 单帧 ROI 软件验收 PASS。默认配置、面积及边界测试、离线集成和工具回归已验证。场景准确率、更多正检测图像、实景标定和物理 USB 拔插留待最终整机测试。 [ROI 算法与证据](roi_algorithm.md)

S05 多帧视觉状态软件验收 PASS。进入和离开确认、无效及超时保护、重复和乱序过滤、缺号、重启及 uint32 回绕均有确定性测试。Headless 快照、主动超时及前置工具回归已验证。整机视觉准确率与实景标定仍待验收。 [S05 算法与证据](vision_state_algorithm.md)

S06 正式固件软件验收 PASS。C++ 主机断言、S04/S05 参考对比、USB 开关构建、依赖和 factory 分区检查通过。新固件板端行为及动态内存待实测。 [正式固件架构与证据](architecture.md)

## S07 规划及软件验收

| 检查项 | 结果 |
|---|---|
| 板图、正式源码、生成的 sdkconfig 与锁定驱动核查 | PASS，摄像头、存储、USB、UART0、绑带和板载灯资源已核对，SD/JTAG 复用为条件性分配 |
| 两路 HX711、外围 I2C、舵机 GPIO 与控制器/定时器 | PASS，集中配置，编译期冲突检查与注入冲突检查通过 |
| 正式固件与 S04/S05 回归 | PASS，ESP-IDF v5.5.4 USB 默认关闭及开启构建通过，C++ 原生和跨语言对比通过。[构建](../logs/s07_build.log) · [USB 开启构建](../logs/s07_build_usb.log) · [静态检查及回归](../logs/s07_checks.log) |
| 接线、地址、电平、供电及机械行程 | [文档](hardware_pinout.md)已记录条件，实物验证留待 S08～S10 |

## S08 双路称重软件验收

| 检查项 | 结果 |
|---|---|
| 24 位协议、脉冲数、有界等待、错误路径和双路隔离 | PASS，原生 C++ 与模拟协议测试通过 |
| 滤波、去皮、带符号校准、无效与过期数据 | PASS，主机覆盖校准记录缺失、非法及存储读取错误 |
| 线程安全快照、NVS、板级 GPIO 检查、默认禁用和可选启用 | PASS，ESP-IDF v5.5.4 开关两版通过，关闭版无 HX711 应用符号。 [主机测试](../logs/s08_tests.log) · [构建审计](../logs/s08_audit.log) |
| 实机接线、波形、ADC、去皮校准、NVS 断电恢复与真实精度 | 待实物验证。 [接线与校准](hx711.md) |

## S09 温湿度与显示软件验收

| 检查项 | 结果 |
|---|---|
| 协议、CRC、过期及失效、地址、初始化清理、设备故障隔离 | PASS，模拟 I2C 与原生 C++ 检查通过 |
| SSD1306 页布局、字模、裁切及状态首页 | PASS，128×64 [离线 framebuffer](../logs/s09_home.pbm) 与[预览](../logs/s09_home.png)已生成 |
| ESP-IDF 构建、默认关闭、两个控制器及前置回归 | PASS，默认关闭、外围两模块、含 HX711、以及两个单模块构建通过。 [主机测试](../logs/s09_tests.log) · [构建审计](../logs/s09_audit.log) |
| 实物地址、电平、总线共存、温湿度测量及屏幕显示 | 待上板验证。 [接线及启用](environment_display.md) |

## S10 挡板控制软件验收

| 检查项 | 结果 |
|---|---|
| GPIO21、LEDC、默认禁用及启动静默 | PASS，板级检查、镜像符号审计及模拟启动通过 |
| 显式使能、机械配置与 NVS、队列、超时、关闭和停止 | PASS，主机模拟覆盖正常、超时、停止失败及存储失败路径 |
| 前置回归与正式固件 | PASS，5 项主机测试、默认关闭、舵机单开、维护入口及全开构建通过。 [主机](../logs/s10_tests.log) · [构建审计](../logs/s10_audit.log) |
| PWM 波形、供电、实物行程、动作准确率和闭合可靠性 | 待实物验证。 [机械标定](servo.md) |

## S11 定量出粮软件验收

| 检查项 | 结果 |
|---|---|
| 双路预检、基准、粗细出粮、有限补粮及稳定结果 | PASS，确定性主机模拟 |
| 控制权、异步回执、优先关闭、失效、时间预算与故障锁定 | PASS，含舵机状态机集成及故障注入 |
| 默认关闭、构建及 S06～S10 回归 | PASS，6 项主机测试、三种构建与资源审计。 [测试](../logs/s11_tests.log) · [构建](../logs/s11_audit.log) |
| 实际流量、物理挡板闭合、真实定量误差及 2 g 指标 | 待整机实测。 [算法与接口](dispense.md) |

## S12 统一喂食软件验收

| 检查项 | 结果 |
|---|---|
| 自动到访、普通请求、冷却及限额 | PASS，主机模拟覆盖锁存、有效重量和统一安全前置检查 |
| 预留、保守结算、时钟回拨、存储失败及重启恢复 | PASS，确定性模拟核对写入顺序、事务关联及保守锁定 |
| 默认关闭、三种固件构建及 S06～S11 回归 | PASS，7 项主机测试与镜像审计通过。 [测试](../logs/s12_tests.log) · [构建](../logs/s12_audit.log) |
| 可信时钟实装、实际接线、定量及无人值守安全性 | 待后续实测。 [算法与接口](feeding.md) |

## S13 网络与时间软件验收

| 检查项 | 结果 |
|---|---|
| 私有配置、STA 状态、IP 丢失、重连退避及停用 | PASS，主机状态机与固件编译验证 |
| SNTP 生命周期、同步年龄、异常跳变及 S12 时间边界 | PASS，确定性时钟验证过期和回拨，额度及恢复记录保留 |
| 默认关闭、联网安全版、集成及全开 | PASS，8 项主机测试及五种构建，含原生 USB 文本日志安全版。 [测试](../logs/s13_tests.log) · [构建](../logs/s13_audit.log) |
| 板端联网、真实 SNTP、断线恢复及动态内存 | 待实测。板卡仅连接摄像头和 USB。 [实机命令](network_time.md) |

## S14 OneNET 软件验收

| 检查项 | 结果 |
|---|---|
| 设备级 Token、TLS 主机名和时间验证、订阅、重连与队列边界 | PASS，主机逻辑和固件构建验证 |
| OneJSON 属性、有效位、故障与喂食结果、平台回复关联 | PASS，主机测试区分 PUBACK 与应用层回复、处理拒绝及超时 |
| 远程有效期、持久化高水位、重启去重与 S12 协调 | PASS，模拟与集成构建验证；当前安全固件拒绝执行 |
| S06～S13 回归及五种构建 | PASS，9 项主机测试，默认无 Wi-Fi / MQTT，安全版无外围或实际喂食选项。 [测试](../logs/s14_tests.log) · [构建](../logs/s14_audit.log) |
| 物模型导入、真实热点联网、TLS、平台消息、动态内存、≥95% 上传和远程响应 | 待实测。设备仍仅接摄像头及 USB。 [操作](onenet.md) · [物模型](onenet_model.md) |

## S14R 板端联网短测

| 检查项 | 结果 |
|---|---|
| PSRAM、摄像头、双模型、Wi-Fi/DHCP、SNTP | PASS，用户实测视觉持续至第 280 帧，约 2.174 FPS |
| 专用证书身份、TLS、MQTT、四项订阅 | PASS，固定名称版 `phase=6 error=0` |
| 平台短测应用层确认 | PASS，提交和确认均为 12，拒绝、超时和待确认均为 0。仅统计本次短测 |
| 动态内存和稳定性 | 短测无异常重启或分配失败。内部历史最低 3,859 B，最大连续块 9,728 B。MQTT 与 HTTPS 共存待评估 |
| 热点断线、自动重连、恢复后上报 | H02 C 补证 Wi-Fi、IPv4、SNTP 与 MQTT 自动恢复。MQTT 恢复时刻及恢复后确认计数未提供。S14R PASS。 [证据与风险](onenet_board_test.md) |

## Carrier Board V1.4 回归矩阵

| 历史模块 | 原验收 | H01 / V1.4 待验收 |
|---|---|---|
| S08 双 HX711 | 历史映射下软件 PASS | 主机回归 PASS，V1.4 引脚与通道校准 NOT TESTED（H04） |
| S09 SHT40/OLED | I2C SHT40/SSD1306 软件 PASS | 历史协议回归 PASS。H02 B 实屏通过，H03-A 双路采集 PASS。 |
| S10 舵机 | 位置挡板模型软件 PASS | H01 拒绝执行。360° 转速、方向、停止与电源默认关断 NOT TESTED（H05） |
| S11 定量出粮 | 猫碗增重主控软件 PASS | H01 拒绝执行。粮仓减重主控、猫碗辅助及故障注入待 H06，实际精度待 H07 |
| S12 统一喂食 | 安全仲裁及账本软件 PASS | 主机回归与 H01 请求拒绝 PASS，实际自动/远程联动待 H08/H09 |
| S14R 联网 | PASS，H02 C 补证重连 | H01 TLS 配置及主机回归 PASS，H01 实际联网、热点恢复 NOT TESTED |

| H02 验收 | 状态 |
|---|---|
| SSD1309 驱动、显示和安全软件 | PASS |
| SSD1309 单屏实机 | PASS，H02 B |
| SSD1309、OV3660 与双模型实机共存 | PASS，H02 B |
| SSD1309、视觉与 OneNET 实机共存 | PASS，H02 C |

H02 构建、主机证据与实物测试条件见 [SSD1309 单屏验收](ssd1309_h02.md)。

H02 B 实屏和双模型共存 PASS。H02 C 外设、联网共存及热点自动恢复 PASS，详见 [实机补证](ssd1309_h02.md)。

H02R + H03-A 三版构建、包校验及 13 项主机测试通过，B 版实机双 UART 采集 PASS，OLED 初始化 PASS，电测与掉电恢复待验。 [构建和采集](deploy_h02r_h03a.md)

### H03-C · 2026-12-20
| 项目 | 判定 | 证据 |
|---|---|---|
| H03-B1 双路首次有效帧 | PASS（用户实测） | ROOM 47.3% 22.2°C、TANK 45.7% 22.8°C，各 18 B，parsed=1，bad=0 |
| 双栏、时钟、锁、独立过期恢复、边界 | PASS（主机） | [15/15](../logs/h03c-dashboard-host.log) |
| D 构建及包完整性 | PASS | [校验](../logs/h03c-dashboard-check.log) |
| D 初版实屏、持续更新、视觉和启动锁 | PASS | 用户确认屏幕，[两路各 142 帧](../logs/h03c-D.log)，视觉至 320 帧 |
| 单路停报及恢复、扩栈版动态内存 | NOT TESTED | 初版 OLED 仅余 188 B，[复测步骤](oled_h03c.md) |

2026-12-20 [最终验收与交接](h04a.md) 覆盖旧待测状态。D 36760d275 核心、扩栈、TANK 隔离、双路及 OLED 恢复 PASS，ROOM 反向 NOT TESTED。E 双 HX 原始采样软件 PASS，实机 NOT TESTED，BLOCKED 等待 Windows COM17 和供电隔离验证。

2026-12-20 H04-A E 实测 FAIL，验收 BLOCKED。grep -aE 'rst:|ELF file|hx_raw:|SSD1309|uart_env:' logs/H04-E.log 按启动段复核，5 次 USB_UART_CHIP_RESET，ELF d62a41994。双 HX 无有效样本，末段 67.771 s 各 fault=165、timeout=0，OLED NACK，两路环境无有效帧，Vision 至 frame=140。优先核对整板外设供电及 PER_READY。无法据此判定断线恢复、载荷响应或串扰。未改固件。Git 不可用，差异 logs/h04-review.diff。下次仅复核 E 正常供电连续日志。

2026-12-20 H04-A 补充核对。用户确认电池接通、OLED 和温湿度正常，仅插拔 HX711 SCK/DT。E 未标定重量占位符合设计。按 ESP-ROM 分段复查 logs/H04-E.log，末段 61.001 s 两路 parsed=0，64.761 s OLED valid=0，67.771 s 双 HX n=0。此前 FAIL 限于该日志，现场与文件对应关系待核，撤回公共供电优先判断。验收 BLOCKED，先核对 capture.ps1 的 Saved 文件及稳定连接时段。无固件改动，差异追加 logs/h04-review.diff。

2026-12-20 E 静态复测 FAIL，硬件验收 BLOCKED。更新后的 logs/H04-E.log 46799 B 替代旧文件。Python 按 ESP-ROM 分段，见 logs/h04-static-summary.txt。一次明确 USB_UART_CHIP_RESET 后 E d62a41994 至 144.971 s，双路各 143 条全无效，n=0/timeout=0/fault=357，HX 栈余 1600 B。环境 28/28 无效，OLED NACK，Vision frame=300。约 400 ms 一次故障符合协议错误退避，未确认电平或根因。下一步核对 COM17 与实屏是否同板同次启动。未改固件，Git 元数据缺失，差异 logs/h04-static.diff。

2026-12-20 用户最新观察为 ESP32 上电正常、OLED 熄灭，符合 logs/H04-E.log 中 1.511 s SSD1309 NACK，熄灭时刻未定。grep 复核启动时序。优先核对外设供电与 PER_READY，根因未定，H04-A BLOCKED。未改固件，差异追加 logs/h04-static.diff。

2026-12-20 用户确认修复 OLED GND 后屏幕与温湿度恢复，HX711 模块、GND、3V3 已检查正常，仍报告无响应。sha256sum logs/H04-E.log 仍为 88319f9e…，无修复后采样证据。grep 复核 logs/deploy-nets.log 与 hx711.cpp，H04-A BLOCKED，下一步核对新 hx_raw 计数，必要时检查 U12 两侧 SCK/DT。未改固件，Git 不可用，差异 logs/h04-ground.diff。

2026-12-20 OLED GND 修复后 E 复测。Python 按 ESP-ROM 分段统计 logs/H04-E.log（58630 B，cdf8ec03…），见 logs/h04-ground-summary.txt。两次 USB_UART_CHIP_RESET，末段至 147.081 s。OLED、环境、视觉共存 PASS，ROOM/TANK 各 141 帧 bad=0，Vision 320，Internal min 86559 B。HX 原始采样 FAIL，145 次汇总粮仓仅 2 次有效快照，n=184 fault=213，单窗最大跨度 14655424。碗 n=0 fault=362。两路 timeout=0。根因未定，验收 BLOCKED，下一步优先核查 H4/H5 与 U12 两侧 SCK/DT，区分协议与饱和错误。未改固件，Git 不可用，差异 logs/h04-ground-review.diff。

2026-12-20 交换两 HX711 后 E 版双路持续原始采样 PASS，覆盖此前静态失败结论。sha256sum、Python 按 ESP-ROM 分段核对 logs/h04-swap-56ce58e4.log，见 logs/h04-swap-summary.txt。两次 USB_UART_CHIP_RESET，末段 OLED 1.508 s NACK，4.618 s 恢复，5.538 s 起双路均有效至 147.098 s，各连续 142 条有效汇总。H5 TANK 1670 样本，11.76 SPS，启动 timeout=3；H4 BOWL 1540 样本，10.85 SPS，启动 fault=7。之后无新增错误。速率按首末有效汇总 Δn/Δus 计算。环境各 136 帧 bad=0，Vision 320。未定位原故障，启动一致性、独立加载、卸载恢复、串扰及电气验证待测，H04-A 整体验收未完成。保持现接线，不进入标定。Git 不可用，差异 logs/h04-swap.diff。未改固件。

2026-12-20 E 版双路连续采样 PASS。sha256sum、Python 按 ESP-ROM 分段并计算每秒 raw 快照中位数，见 logs/h04-load-0da515f0.log 和 logs/h04-load-summary.txt（区间秒左闭右开）。排除复位前残段，末段两路各 144/144 有效，1693/1562 样本，11.76/10.85 SPS，均零超时零故障。约 75 s TANK −15136、BOWL −26.5，约 103 s BOWL +15107.5、TANK −177。可见独立阶跃，未确认操作顺序和空载基准，不能判定物理映射、回零或机械串扰验收。待用户确认动作，未标定、未改固件。Git 不可用，差异 logs/h04-load.diff。

2026-12-20 用户确认起初双侧有载，清空后猫碗 40 g、移除并转移至粮仓、卸载、双空、最后仅碗未知载荷。sha256sum、grep/awk 对照 logs/h04-load-0da515f0.log 与 logs/h04-load-summary.txt，按复位后秒数重建。9–21 s 双空、24–40 s 碗 40 g、46–73 s 仓 40 g、78–101 s 双空、约 103 s 后仅碗未知。相对首段双空 BOWL +16118，TANK +15098；第二段双空相对首段 TANK −94、BOWL −194.5 码。约 75 s 是仓卸载，103 s 是碗未知加载，纠正此前可能同时加载的推测。H04-A 本轮映射、载荷响应及近似回零定性 PASS。未见同量级串扰，121 s 空仓另有小阶跃，定量串扰及电气时序未验证。未估重、标定或改固件，Git 不可用，差异 logs/h04-align.diff。

## H04-B F · 2026-12-20

| 核查 | 结果 | 证据 |
|---|---|---|
| H04-A E 归档 | 核心 PASS，精确时序和串扰量化 NOT TESTED | logs/h04-load-summary.txt、用户操作顺序 |
| 独立正负标定、实测 ADC 回放、滤波、失效、单路清除、OLED 隔离、锁定 | 软件 PASS | logs/h04b-host.log |
| 写入、commit、短读、损坏、重启恢复 | 主机模拟 PASS | tests/weight_test.cpp、logs/h04b-host.log |
| USB 行协议及回复、日志 | Linux PTY PASS | tools/deploy/test_weight_usb.py |
| F 构建、入口、历史包、ZIP | PASS | logs/h04b-final.log、h04b-elf.log、h04b-check.log |
| Windows COM17、标准物与第二载荷、负漂移、OLED、栈和堆、重启及真实断电后恢复 | NOT TESTED / BLOCKED | [人工验收步骤](h04b.md) |

2026-12-20 F 实机回传。Python 正则与 grep 对照 logs/H04-F-20261220-{224214-801478,225210-479887}.log，见 logs/h04b-field-summary.txt。串口去皮、重标、拒绝保护、运行时保存读回与故障失效恢复 PASS。最终 hopper zero=-539983 scale=405.24 rev6，bowl zero=461099 scale=386.43 rev10。1684–1834 s OLED、环境及双 HX 先后失效恢复，原因待确认。末尾 Vision 4780，internal min 75915 B，OLED/视觉/称重/写入栈余 1056/2956/2604/2476 B。两次采集 uptime 延续，不能证明重启恢复。F 与 E 原始符号及灵敏度对应关系互换，须确认实际加载侧和载荷。OLED 实屏、独立精度及完整断电恢复待验收。保留现有参数，不自动去皮。无固件修改，Git 元数据不可用，差异 logs/h04b-field.diff。

## H05-B1-PWR-R2 · 2026-12-22 至 2026-12-23

| 验收项 | 状态 | 证据或后续条件 |
|---|---|---|
| R1 一份状态及四次异常、收发路径 | 审计完成，根因待证 | [审计](h05b1-r2-audit.md)、logs/r2-history.sha256 |
| 单 RX、称重分流、队列及 TX 压力、模拟引脚、心跳、首因与原功能 | 软件 PASS | logs/r2-host.log 21/21、r2-usb.log |
| A/B/C 三轮 full 和一轮 low 各 60 s | Linux PTY、Windows COM17 正常通信 PASS | [23:48 实测](../logs/r2-field-234823.txt) 5996/5996，0 写超时、0 心跳超时、0 缺号，最大 62.994 ms，13 帧控制回复完整 |
| D/E/G/H/I 心跳停止、STOP、错误/重复/迟到、队列、TX | 模拟及 COM17 DRY 七例 PASS | [00:02 实测](../logs/r2-field-000228.txt) 两次超时末拍至关断 130.810/132.262 ms，STOP、错误令牌、重复序号、迟到处理符合预期。H/I 各 29/29 拍，丢 2 条 full 和 5 条 status，结束帧完整。I 为固件注入 250 ms TX 暂停 |
| F 断开与重连 | 标志模拟及主机中断 PASS，物理断联 BLOCKED | 延期至 ESP32 独立供电阶段，仅 DRY，保持现有 PCB 供电跳线 |
| 双包、构建配置、历史归档、ELF 安全检查 | 软件 PASS | logs/r2.sha256、r2-check-final.log、r2-elf-final.log |
| 真实视觉、OLED、双 SHT40、双 HX711 共存与原参数、堆栈 | H04 运行 PASS（用户确认），单独掉电保持待证 | frame 100–460，两路 parsed 40–211，双 HX 各 169 条有效，OLED 任务 17 次上报。RX/TX 栈最低 2304/1984 B，内部堆最低 56311 B。low 抑制日志。用户确认手动标定，四组只读快照一致。[参数基线](project_status.md) 按 revision、zero_offset、counts_per_gram 依次为 Hopper 7/-537613/405.24、Bowl 12/457542/388.64，禁止改写 |
| TX 诊断 | 已归档 | 普通日志发送失败 52→84→84→1561→1561，套件内无新增。low 抑制 151 条，拥塞注入共丢 7 条控制回复 |
| R2 封存真实版人工 B1 测试准入 | 静态审核 PASS，实测放行已暂停 | [复核记录](../logs/r2-b1-release.log) 含 13 个 ZIP 和两份 ELF。[人工操作单](h05b1-r2-release.md) 要求 MG996R 断开、独立物理断电和逐档审核 |
| B1 500 ms | FAIL，故障锁存 | [002012 第 44–61 行复核](../logs/r2-field-002012.txt) 11/11 拍，508.963 ms 软件窗口，gpio_readback_fault，首读未低，后续读低，清理未确认 |
| B1 现场供电条件 | 用户确认 | BAT_B 已接入，总开关已开，电池、开关和跳线同 R1，MG996R 始终断开。[A/B 支路网络](../logs/r2-field-002012-supply.txt) 不能代替 B 路电测 |
| B1 电气验收及后续档位 | BLOCKED | 用户确认 LED3 全程未见亮、ESP32 及其他外设正常、各点未测电压。5V_SERVO 建立和关断均未证实。独立切断执行器供电，暂停全部使能，1000/2000 ms 未执行。禁止 B2、PWM、投喂 |

## H05-B1-PWR-R3　2026-12-23

|项目|状态|依据和限制|
|---|---|---|
|R1、R2 GPIO 对比|离线 PASS|[源码与反汇编](h05b1-r3-audit.md)。目标配置未见变化，指令时序不同，未定因|
|R3、R3-DRY 构建与隔离|软件 PASS|[包和 ELF 检查](../logs/r3-elf.log)，DRY 无 bench W1TS，真实版无模拟注入，均无 PWM / 投喂入口|
|首读、延迟、持续高、反弹、锁存、配置、重复 STOP 和期限|主机 PASS|[47/47 CTest](../logs/r3-native.log)，含原有 21 项。未验证实际时间或电压|
|Windows 客户端逻辑|Linux PTY PASS|[解包回放](../logs/r3-packaged-pty.log)、[四轮模拟长测](../logs/r3-pty-long.log)，故障后能查询，阻塞、半帧或写超时不授权重试。未运行 Windows|
|物模型、称重、NVS、H04|软件回归 PASS|[2 项物模型与旧客户端](../logs/r3-legacy-pty.log)，原命名空间、参数和算法保留。未读写实机 NVS，未验证 R3 现场负载与堆栈|
|R3 USB 与电气测量|BLOCKED|无实机授权。R2-DRY 实机结果独立保留。物理断开重连等待独立供电，禁止改跳线|
|R2 真实 500 ms 与 B1 后续放行|FAIL / HOLD|[首读失败](../logs/r2-field-002012.txt)，无节点电压。[供电设计与测点](h05b1-r3-power.md) 已复核，A、B 均待外部波形。保持物理断电，禁止复位、烧录、真实使能、PWM、舵机和 B2|

## 2026-12-23 晚 R3-DRY 回传补证

|项目|判定|证据与限制|
|---|---|---|
|COM17 四轮正常通信|PASS|[十组交叉核验](../logs/r3-field-221623.txt)，正常 5996/5996、最大 63.221 ms、缺号与主机超时均 0，控制帧完整|
|通信故障注入|7/7 PASS|静默、STOP、错令牌、重复序号、迟到、队列和 TX 停顿符合预期。queue/stall 丢 2/5 条控制回复，停顿场景 29/29|
|模拟 delayed、锁存、STOP、状态|PASS|[诊断与时序](h05b1-r3-field.md)，first_physical=0、first_input=1、first_latch=0，重复 STOP 后首因不变|
|模拟 stuck、rebound 与板端重新授权拒绝|实机未执行|四次启动在客户端查询后中止，未向板端发新 start，主机回归结果另列|
|标定、H04 共存|参数匹配，后续异常待核|四组 PARAM 符合人工基线。正常窗口负载有运行证据，221553 出现 OLED 写失败和双 HX711 无效，两路称重恢复，OLED 恢复未证实|
|物理断连与真实电气|BLOCKED / HOLD|物理 USB 拔插延期，R2 实际 500 ms 故障未结案。R3 真实版继续封存，禁止 B2|

## 2026-12-24 H05-B1-PWR-R3 真实版放行复核

|项目|判定|证据与限制|
|---|---|---|
|B 路静态输入|PASS|[用户两轮汇总](r3-500-measurements.csv)，BAT_A 8.03 V，BAT_B、CN2.2、F1.2、C40.1 各 8.01 V，R17.1 为 0.471 V|
|默认关闭|PASS，限已测静态条件|U6.3、Q5.3、U4.2 各 0 V，R4.1 为 7.92 V。仪表阻抗未核。换版后重新核对|
|R3-DRY 通信与 delayed|实机 PASS|[四轮正常及七项通信注入](h05b1-r3-field.md)，delayed 锁存、查询与重复 STOP 通过。丢回复风险保留|
|stuck、rebound|主机 PASS，实机未执行|[两个角色模拟](../logs/r3-release-ctest.log) 仅验证软件。故障后新 start 被客户端预检阻止。物理 USB 拔插另列 BLOCKED|
|H04 外设与标定|称重恢复，OLED 实屏待确认|用户确认主动关开总电源，标定保持 Hopper 7 / −537613 / 405.24，Bowl 12 / 457542 / 388.64|
|封存一致性与交付|离线 PASS|[审核](h05b1-r3-release.md)，[解包测试](../logs/r3-release-package.log) 与 [PTY](../logs/r3-release-pty.log) 通过，Windows、COM17 和真实刷写未执行|
|首次动态空载 500 ms|仅有条件放行，尚未执行|MG996R 断开、独立物理切断、静态复核与测量准备均满足后，按[单次操作单](h05b1-r3-500.md)人工授权一次。禁止重试|
|动态建立、实际关断与 GPIO1 首读异常根因|待验证|R2 失败记录保留。等待真实 GPIO1、ENA_B、5V_SERVO 波形及日志，软件时间及 LED 均不足以证明电气状态|
|更长时长、B2、PWM 与投喂|禁止|每次结果均先停下审核，无下一档授权|

## 2026-12-25 R3 真实版及 CLIENT2

|项目|状态|依据|
|---|---|---|
|R3 软件审计、Windows 烧录、真实版状态|PASS|原审计及[用户现场摘要](client2-review.md)，17:26:08、17:27:22 均关闭无故障|
|OLED、双 HX711 恢复|PASS|现场确认，未改标定|
|首次授权错误|ROOT CAUSE CONFIRMED|前导 ASCII 空格，约 9.734 s 后 STOP，软件记录无 GO，实际使能 NOT EXECUTED|
|CLIENT2|离线放行 PASS|[解包回归](../logs/client2-packaged.log)，Windows 新入口未实测，旧名额不复用|
|真实版默认电压|待确认|VBAT_B、Q5 Gate 约 8 V，08、11、16 缺数值，见[表](client2-measurements.csv)|
|动态电气 / B1 / B2|PENDING / HOLD / BLOCKED|仅限满足条件后 CLIENT2 单次人工空载 500 ms，结果待审|

## 2026-12-26 CLIENT2 真实空载 500 ms

|项目|判定|证据|
|---|---|---|
|人工授权、使能与通信|PASS|[实机复核](r3-211553.md)，一次 GO、501.558 ms 软件窗口、11/11 有效、最大 55.768 ms|
|关断首读|FAIL|首读输入高，锁存低，安全重写一次，随后读低，gpio_readback_fault 保留|
|实际电压建立及关断|未证实|用户目视 LED3 短亮约半秒，未测轨压。B1 HOLD，B2 BLOCKED，禁止再使能|

## 2026-12-26 GPIO1 首读工程调查

|项目|判定|说明|
|---|---|---|
|软件证据交叉核对|PASS|[ELF、网络、日志与主机回归](../logs/gpio-offline.log)，26/26；未验证实际时延|
|关断首次输入高|REPRODUCED / FAIL|[假设矩阵](h05b1-gpio-readback-investigation.md)，首输入高、随后锁存低、重写一次，不能定性误报|
|动态轨响应 / 精确 5 V / 物理关断|OBSERVED / UNVERIFIED / UNVERIFIED|灯亮约半秒，无实测波形|
|H05-B1-GPIO-DIAG|设计完成，实验 HOLD|[隔离与测量条件](h05b1-gpio-diag-design.md)，模组及失电反灌证据不足，无新授权|
|B1 / B2|HOLD / BLOCKED|旧标记、锁存和全部安全期限保持|

## 2026-12-27 · DEMO-01

|项目|状态|证据及界限|
|---|---|---|
|六份日志解析、双路历史曲线、回放导出|PASS 主机|dist/demo/evidence/summary.csv。225210 有两行拒收。有效率按已解析报告统计|
|离线浏览器|PASS Firefox|双分辨率截图，历史切换、暂停、倍速和拖动到故障末帧。见 dist/demo/evidence|
|只读串口、残帧、断线、HTTP 处理器|PASS PTY / 进程内|logs/demo01-tests.txt。TCP 监听在工作站被拒，Windows 端、COM17 待验|
|模拟请求与人工转移|PASS 软件 / 实物待测|合成数据检查决策、差值和独立 CSV。无真实出粮|
|DEMO-01-SENSE|BUILD PASS / 现场待验|logs/demo-build.log 与 logs/demo01-package.txt。F 分区一致。相机、OLED、环境、称重、负载与安全电平未作实测|
|OneNET、微信|本轮未接入|历史 TLS 回执不转移为本轮通过|
|B1 / B2|HOLD / BLOCKED|电池 B、MG996R 必须断开。无新授权、无动作|

## 2026-12-27 ACTUATOR-02A 隔离诊断

|范围|状态|证据和剩余约束|
|---|---|---|
|BATTERY_B_STATIC_ISOLATION|PASS|[用户报告](../tools/actuator02/windows/isolation.csv) B、MG996R 拔离。U4.2、C40.1、R3.2、R4.1、Q5.3 静态均 0 V。瞬态反灌待证。|
|GPIO1 隔离版|RELEASED 限一次人工数字诊断|[最终审核](actuator02.md) 与 [程序审计](../logs/actuator02/audit.txt)。GPIO2 下拉输入，无 PWM。更换固件复位时旧 RAM 锁存会消失，旧故障结论保留。Windows 与实际 100 ms 诊断 NOT TESTED。|
|GPIO2 捕获|BENCH CANDIDATE|独立 IDF 链接与合成数学测试 SOFTWARE PASS。未上板，无 U3 输出证据。|
|电源与执行器|B1 HOLD，B2 BLOCKED|5V_SERVO 动态建立、关断、负载与温升未验。无动作或出粮验收数据。|

## 2026-12-28 ACT02A 回传

[现场复核](act02a-field.md) 确认 R3 读回及新应用烧录校验成功。五份状态帧均 off、fault=0。三次 once 均在 reserve 之前终止，关断诊断 NOT TESTED。ACT02A GPIO CLIENT2 离线通过，同一原始隔离诊断限一次。电池 B 及舵机继续拔离，B1 HOLD、B2 BLOCKED。

## 2026-12-28 ACT02A CLIENT2 实测更新

[单次隔离诊断已执行](act02a-result.md)。现场通信与证据复核通过，GPIO1 首读故障复现，关断未通过正式判据。保留原锁存及已用标记。B1 HOLD，B2 BLOCKED。

## 2026-12-29 ACT02B

|范围|状态|证据与缺口|
|---|---|---|
|GPIO1 分级判断|SOFTWARE PASS|[ACT02A 原记录回放](../logs/act02b/field.txt) 首高、重写后低，原 fault 保留。无轨压证据。|
|GPIO2 隔离采集|单次人工 RELEASED|[ELF](../logs/act02b/audit.txt) 和 [现场条件](act02b.md)。5 脉冲实际捕获待测。|
|B1 / SERVO|REVIEW-HOLD|封存双拒绝。待动态电源、受控负载、U4.3 和独立断电审核。|
|闭环与 DEMO-01|主机 SOFTWARE PASS|[正式仲裁及主机模拟记录](../logs/act02b/feed.txt)。未接真实投喂，未验 ±2 g。|

## 2026-12-29 ACT02B 现场回传（取代原待测状态）

[现场复核](act02b-result.md) · 隔离 GPIO2 实测 4/5，4 × 1500.25 µs，3 × 20000 µs，FAIL。STOP 已回，fault=1，禁止重复。R1 主机、构建和 ELF 审核 SOFTWARE PASS，实机 NOT TESTED。B1 HOLD，舵机 BLOCKED。

## 2026-12-29 ACT02C

[隔离复测与证据清单](act02c.md)。PAD-R1 单次同板隔离包 RELEASED，5 个完整脉冲、4 周期、第五下降沿屏蔽和无额外边沿等条件待现场复核。上一版实测仍为 4/5。B1 和 SERVO 构建与软件回归通过，真实供电和动作未放行。双秤 C++ 端口仅主机联测及目标交叉编译，非真实 ±2 g 或动作成功率证明。

## 2026-12-29 ACT02C 现场结果

[隔离 GPIO2 PAD PASS](act02c-result.md)。首末完整、5 脉冲、4 周期、第五下降沿屏蔽、恢复及 STOP 已复核。LED3 观察待补。U3 输出、真实供电及运动未验。

## 2026-12-29 ACT03

[复核及最小证据](act03.md)。ACT02C LED3 暗已补齐。ACT03 电源测量版人工单次放行。接 B 默认值、窗口显示、停后 1/5 s 及数字关断待实测。DZQJ 4.8–7.2 V，启动电流未知。舵机版只完成软件审核，实际信号、供电及转动未验。

## 2026-12-29 ACT03 实测

[短时读数待核实，B1 HOLD](act03-result.md)。用户确认表显 5.12 V 后短暂 7.99 V，最终回零；无录像，1 s 和 5 s 残压未知。未确认实际峰值。数字关断重写后低，fault=1，轨压未确证。舵机 BLOCKED。
