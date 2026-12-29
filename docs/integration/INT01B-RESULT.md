# INT01-B 联合感知联网候选

W1 已完成。后续现场包和 R3 身份核验以 [FINAL-R3](INT01B-W2.md) 为准。下文保留构建冻结时记录。

2026-12-30，task-00/integration。四个干净构建均使用 7946462628250883f25ce642083385d66a87f3c8，IDF v5.5.4，ESP32-S3 N16R8。335bddd 为发布工具提交。仅此构建版本进入 W2 候选，e2748f8、5bbca48 的早期镜像已撤出发布目录。未烧录、未接触 COM17、未向云发送请求。实板联调和端到端验收待 W2。

|用途|APP 字节|APP SHA256|
|---|---:|---|
|FULL PRIVATE|3633456|402868c2bbe09fa34ca6d9316c55a63e4705292c2d58aa976d78dc5082a92365|
|CORE PRIVATE|966192|826189ecb965e722b45eec72110bbeef945a1c419f2d13b82c8bd328a12c9de1|
|FULL PUBLIC|3633312|900ada2da7973bfb8a6e3dd1e8e082f4f7b2fb8f4545544189fe2206cc591ef2|
|CORE PUBLIC|966032|e005f839be7b51be5d79fe0bdaee3e917db2ac665535a6b378daea975aa533bd|

## 变更边界

从 ff3c3b08a5957ae71b0e711d1d9210f76732bde9 出发。56b6ba1 精确引入 C 的 fd28056 → d5a98e77aa56081ac4790a7d4559ea12b03b19f3 固件差异与 W2 工具。双方相对 5b5f471 唯一重叠的 tests/CMakeLists.txt 并存 native_behavior 和 native_sense_iot。保留 H04 原保护、显式 SENSE_IOT 授权、旧 profile、TLS 外部分配和分区。未合入 C 后续业务分支。复用 1af36fb 的身份和 app-only 写入工具，参考 2e29798 的采样 UTC 映射和过滤后诊断。d7bbec5 仅从 C 工具树运行交接。

97d56f1 在 081bd3b 上应用 54ec0e2467f02dc313047174778a90ebcd742033 运行时增量，f6dc4ca 的离线工具保留在 B 交付。e2748f8 接入系统快照、诊断及独立构建。5bbca48 复用 D 2282a88 的 D02 客户端和 A 的接口模拟。39f397552dc2ee8505c604b347ddf0caae354b24 相对 2911b03 只增加文档和审计脚本，接口无变化。A 接口 ZIP 校验为 0a80905f34ad3d603e5f03fb3a63396baffb274c00ab542d2f987e3df61de60b。7946462 新增上报统计。没有合并 main 或改写独立任务树。

## 运行路径与验收边界

|路径|FULL|CORE|源码及核验|
|---|---|---|---|
|安全启动与诊断|有|有|main/app_main.cpp 设置 GPIO1 LOW，GPIO2 下拉输入，异常读回停止初始化。main/integrated.cpp 复用主循环与控制台，运行时 USB、复位和内存待测|
|称重、双温湿度、OLED|有|有|hx711/weighing_task.cpp、environment_uart/uart_sensor.cpp、peripheral_i2c/peripheral_task.cpp。RAW 与 CAL 均开启，走单个校准任务读取 ADC，不启动第二个 raw_task|
|相机、猫狗 224 INT8、ROI、行为|有|无|vision/vision_task.cpp 解码后顺序运行两模型、evaluate_roi、publish_vision、vis03::emit。tools/vis03/device.cpp 调用冻结 behavior_core，再由 latest_event 和 behavior_view 读取。无 USB 确认、开机去皮或实验限时|
|STA、SNTP、TLS、MQTT、OneJSON|有|有|network/network_task.cpp、time_service/time_task.cpp、onenet/cloud_task.cpp、protocol.cpp。先启动本地感知，等待有效原始值和 FULL 首帧最多约 10 秒，再启动网络。断网不停止采样。时间有效且已订阅后上报，认证和 TLS 致命错误进入 Fault，普通断线按 C 的退避恢复|
|投喂控制|禁用|禁用|仅两种回执订阅。无 servo、dispense、feeding 的 start 入口或舵机 PWM。feeding::Controller、dispense::Controller、dispense::Actuator 和 servo 类型保留给主机测试。行为只读|

以上为源码检查、实际链接和主机模拟。PRIVATE_CONFIG_SELECTED、WIFI_CONFIG_PRESENT、MQTT_CONFIG_PRESENT、CA_VERIFIED、NETWORK_LINKED、ONENET_LINKED、WEIGHT_PRODUCER_LINKED、ACTUATOR_DISABLED 已本地核验。两份私有 APP 均逐字节核对配置与证书，TLS 检查保持启用。公共 APP 无现场凭据，不能用于联网验收。

## 回归与交接

- CMake Release host 构建，ctest --timeout 15 --output-on-failure 通过 51/51。新增 native_int01b 与 native_w2_audit，覆盖记录 CRC、Rev7/12、失效、无效 JSON、数值时间戳对应、离线计划及 ACK。
- bash tools/integration/regress.sh 新目录，R3_FILE 指向原本地历史日志，仅离线读取。D02 27/27，VIS03 和 VIS04 两模式、D 账本、ACT06 STOP 与 feeding → dispense → Mock 通过。目标头文件反向配置拒绝通过。物模型 2/2。python3 -B tools/integration/w2_test.py 共 8/8，Windows 工具在 Linux 用内存 Flash 和合成启动日志测试，未在 Windows 实机运行。
- C 负责平台登录、产品字段与 LIVE，按 [统计协议](INT01B-INTERFACES.md) 验证 W2-A/B。B 用真实 @V4 做 VIS05 时延、恢复和行为判定。D 回传 W1 verified.json、实际安装应用和启动程序摘要、可用时的完整 factory 摘要、Rev7/12 及串口交接。A 只在 W2 实装回执到位后登记恢复。W3 运动需单独授权。
- [资源审计](INT01B-RESOURCE.md) · [现场说明](INT01B-W2.md) · [构建清单与 ELF 检查](evidence/int01b-releases.json) · [主机日志](evidence/int01b-host.txt) · [esptool](evidence/int01b-esptool.txt)

## Presence 追加核查

[三态和云映射核查](INT01B-PRESENCE.md) 中 PRESENCE_ENUM_AUDIT、PRESENCE_CLOUD_MAPPING、PRESENCE_UNKNOWN_HANDLING 均通过固件主机回归。W1 1866 帧均为 ABSENT。C 线原始属性详情的历史值标记补丁通过隔离测试，待 C 接收。固件及 FINAL-R3 发布版本保持不变。
