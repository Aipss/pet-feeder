# PetFeeder — 跨会话项目上下文

## 项目目标与已确认决策
- 正式项目根目录 `/mnt/data/aipss/PetFeeder`，Linux/Zsh，命令行 ESP-IDF v5.5.4，安装在 `/home/aipss/esp/esp-idf`。执行 `source /home/aipss/esp/esp-idf/export.sh`。IDF Python 与 Conda 环境分离；`petdebug` 用于视觉工具，`50torch` 用于潜在训练。
- ESP32-S3 QFN56 rev0.2，16 MiB Quad Flash（QIO 80MHz），8 MiB Octal PSRAM（80MHz），CPU 240MHz，Data Cache 64KB。原生 USB Serial/JTAG `/dev/ttyACM0`，已成功烧录；实际端口需每次核对。当前采用 USB 调试，不提前引入 Wi-Fi 图传。
- OV3660，PID 0x3660，SCCB 0x3c；最终安装为喂食器主视，镜头与猫头基本等高，朝向接近喂食器的宠物，非俯视、非侧视。近处可能只有头部，不能将框底部中心点或框面积当作唯一距离依据。
- 暂定 ROI 为 320×240 主视图下方三分之一，猫头高度，覆盖全宽。半开坐标 [0,160,320,240]，尺寸 320×80，归一化 [0,2/3,1,1]。S04 使用置信度下限 0.6、ROI 重叠比例下限 0.2、框面积比例下限 0.0。ESP-DL 闭区间坐标先转换成半开矩形，再裁切和求交。实景标定留待整机测试。
- 视觉方案：官方 ESPDet-Pico CatDetect + DogDetect 224×224，常驻、串行、共享 RGB888；固定 ROI + 多帧确认 + 食盆重量阈值 + 冷却时间与每日限额。暂不重新训练。不把宠物存在等同饥饿，也不宣称能分类进食行为。
- S05 在连续 5 帧中至少 3 帧进入 ROI 时确认 PRESENT，确认后连续 5 帧未进入时转 ABSENT。输入失效或单调时间达到 2000 ms 无新鲜帧时转 UNKNOWN。uint32 帧号按模判断回绕，缺号及设备重启清空确认历史。四项参数可配置。接口及端侧移植见 [多帧视觉状态](docs/vision_state_algorithm.md)。
- S06 正式工程使用独立视觉任务和按值共享快照，采集时间取自摄像头单调时钟，读取时检查过期。USB 调试默认关闭，启用时通过有界队列独立发送。架构与编译见[正式固件架构](docs/architecture.md)。
- 固定已验证依赖：ESP-DL 3.3.15、cat_detect 0.3.1、dog_detect 0.2.1、esp32-camera 2.2.0；保留 dependencies.lock。两个默认模型编号均为0，Flash rodata 存储。

## 当前板卡实物状态
S13 历史安全版的 ESP32-S3-CAM 当时仅连接摄像头和 USB。外围 GPIO 仍为候选，供电设计与接线、HX711 去皮校准、SHT40/OLED 接线、MG996R 机械标定、实际出粮、无人值守安全及正式产品固件完整板端验证均待完成。S08～S14 的 PASS 为软件验收。当前实机使用无需额外接线的[视觉、Wi-Fi、SNTP 和 OneNET 安全配置](docs/onenet.md)，原生 USB 文本日志开启，所有外围及实际喂食关闭。开发网络是已开启兼容模式的 HUAWEI 手机热点。

S14R 联网验收 PASS，热点恢复由 H02 C 固件补证。当前为已焊接及连接外设的最终 Deploy Board，H6 断开、H7/H8 接通。ESP32 连接 Windows 的 ESP-IDF v6.0.1 环境，Linux 用 v5.5.4 构建。H02R + H03-A 软件就绪，最终 PCB 板端实测待完成。见 [交接](docs/deploy_h02r_h03a.md)。

## 已验证摄像头配置
以现有 `camera_pet_detect/main/camera_pins.hpp` 为准：PWDN=-1, RESET=-1, XCLK=15, SIOD=4, SIOC=5, D0..D7=11,9,8,10,12,18,17,16, VSYNC=6, HREF=7, PCLK=13。20MHz XCLK，正式工程保留 LEDC timer0/channel0 配置字段，S3 的 XCLK 由 LCD_CAM 产生，QVGA JPEG，quality=12，fb_count=1，PSRAM，GRAB_WHEN_EMPTY。SCCB 控制器1。启动时偶有 NO-SOI，后续采集正常；不因此随意修改驱动。

## 实验基线（来自用户实机日志，不是当前会话复测）
| 工程 | 已验证结果 |
|---|---|
| firmware/cat_detect | VGA JPEG 解码85.389ms，首次推理301.789ms，20轮平均123.771ms，两个猫框；释放后 PSRAM 恢复 |
| firmware/camera_cat_detect | QVGA，约123ms检测、135ms pipeline，约3 FPS；80帧空场景，另有猫正样本，置信度0.6654–0.8991 |
| firmware/camera_pet_detect | 猫狗均可正确识别（用户实机反馈）；第2–6帧 Cat约123.03ms、Dog约122.52ms、pipeline约258.36ms，200ms等待，约2.17 FPS；首次635.75ms；镜像2901103B |
| firmware/camera_pet_debug | 已开始开发，是否完成烧录及协议发送待核查 |

双模型首帧释放图像后 internal free=200059B，min=106591B，largest=73728B；PSRAM free=6838220B。内部 SRAM/连续块是联网阶段主要风险。物理 Flash 16MiB，factory offset 0x10000 size 0x7D0000，NVS 0xA000/0x5000，phy_init 0xF000/0x1000。无需提前调整分区。当前 UART 主控制台、USB Serial/JTAG 辅助控制台。

## USB 视觉调试验收方式

S02R 采用 Headless USB Serial/JTAG 接收、自动保存原始 JPEG/标注预览/JSON、ROI 文件加载及离线拼图作为 S02 验收方式。GUI 窗口、鼠标和快捷键作为可选调试功能。宿主机已确认目标设备及读写权限。执行沙箱的串口设备可见性需单独确认。沿用 S01 固件、petdebug 和共享解析器。宿主机 Headless 短测由用户确认通过。完整操作见 [工具说明](tools/vision_debugger/README.md)。单帧结果及 S05 对接见 [ROI 算法](docs/roi_algorithm.md)。

## 其他器件及安全约束
MG996R×1，HX711×2（食盆/粮仓），SHT40×2，OLED×2，18650×2。清单原文为“7.4V 2000mA”，电池与稳压规格待确认。S07 候选分配及电源条件见[硬件资源与候选接线](docs/hardware_pinout.md)。两路 HX711 涉及 SD/JTAG 复用，电气条件待实物核查。外围 I2C 计划先接一个 SHT40 和一个 OLED。摄像头 SCCB 用控制器 1，外围 I2C 留控制器 0。当前锁定的 S3 摄像头驱动以 LCD_CAM 产生 XCLK，舵机预留 LEDC Timer 1 / Channel 1。未确认接线、机械安全、供电前只允许模拟执行器，不执行真实舵机动作。自动/远程/定时统一仲裁，限量、冷却、超时、重量异常、卡粮、重启恢复、去重、失效安全关闭。真实投喂量由用户确认。

S08 双路 HX711 的驱动默认关闭。确认标准接口及 GPIO 复用条件后可启用。状态由 `system_state::read_weight()` 提供，去皮和校准显式触发并分通道保存。接线、启用及校准见[双路 HX711](docs/hx711.md)。

S09 已实现外围 I2C 环境状态与 OLED 首页，默认关闭硬件。SHT40 和 OLED 可独立启用。实际模块型号、地址、供电与总线通信待实测。见[启用与接线](docs/environment_display.md)。

S10 已实现挡板动作控制，默认关闭硬件。启用后先加载机械配置并保持未使能，须显式授权才允许动作。实际安全行程、供电和关闭效果待上板。见[舵机与机械标定](docs/servo.md)。

S11 已实现默认关闭的单次定量出粮事务，使用双路重量、独占舵机控制权和有界关闭。模拟验证通过，实际流量、滤波延迟和出粮精度待整机测量。见[定量出粮](docs/dispense.md)。

S12 已实现统一喂食决策、到访锁存、可信 UTC 时间接口和 NVS 额度账本。任务与自动策略默认关闭，S13 通过 SNTP 提供应用层可信 UTC。真实喂食安全条件待整机确认。见[统一喂食](docs/feeding.md)。

## 验收与外部依赖
原始参考文件见 `docs/reference/`。基本要求：硬件15分，进食/非进食视觉≥85%、≤5s（20分），舵机动作准确率100%、出粮误差≤2g（20分），上传成功率≥95%（15分）；技术路线远程响应≤1s。进阶：定时误差≤1min（10分），<50lux/>1000lux 准确率≥80%（10分），7天记录及趋势（5分），每日3次抓拍相册（5分）。原训练目标90%。当前视觉改为宠物/ROI事件，须由老师确认验收口径；连续3次喂食未进食提醒只能提出重量代理方案，不能等价宣称识别进食。原始每10s采集要求与当前实时检测频率也需记录差异。OneNET 接入、MQTT、HTTP JPEG 上传、微信小程序需实际凭证及最新官方接口，凭证不入库，前端不放管理密钥；无凭证使用 Mock，明确未联调。网络失败不影响本地安全。

## 会话使用方式
每次只执行 `prompts/Sxx_*.md` 指定的范围。先读 AGENTS.md、THISFOLDER.md、docs/project_status.md、docs/session_log.md，再检查实际源码。THISFOLDER 是稳定背景，动态进度写入 status 和 session_log。任务完成或遇到外部阻塞即交接，不自行进入下一模块。实测数据、估算、模拟严格区分。

## Carrier Board V1.4
V1.4 为 UNVERIFIED 候选。H01 两种 profile 都锁住外围、舵机、闭环和远程出粮，保持舵机电源物理断开。S07～S14R 文档中的接线和外设开启方式用于历史记录。当前入口见 [H00/H01 审计与构建](docs/carrier_v14_h00_h01.md)。下一硬件阶段为 H02 单块 SSD1309。

H02 SSD1309 单屏软件通过。仅 V1.4 候选的 GPIO41/42 可由独立单屏配置启用。OLED 实机、视觉共存和联网共存仍为 NOT TESTED。接线、两阶段宿主机验收及回滚见 [SSD1309 H02](docs/ssd1309_h02.md)。
