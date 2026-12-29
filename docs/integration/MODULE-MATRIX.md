# 模块与证据

M 为 main 5b5f471（各分支继承），A/B/C/D 见 [Git 快照](evidence/git.txt)。下表省略 firmware/petfeeder/components/ 前缀，main/ 指同一固件工程入口。F 为 Deploy + SSD1309 + environment_uart + raw + cal，S 为 tools/demo01/sense/stage.py 生成的 F 只读变体，B3 为 S 经 tools/vis03/integrate.py 改写，P 为 B3 联网编译探针。板证均属历史版本，本轮只有离线构建和主机测试。

|项|分支、文件、profile|实现与验证边界|
|---|---|---|
|1 S3 启动|M main/app_main.cpp、board/board.hpp，Deploy|正式入口按配置启动任务。S/B3/P 先 demo_start。历史 F 有板证|
|2 摄像头|M camera/camera.cpp、board/camera_pins.hpp，F/S/B3/P|OV3660 QVGA JPEG，历史 S14R、H04 有板证|
|3 猫狗|M vision/vision_task.cpp、main/idf_component.yml、managed_components/espressif__{cat,dog}_detect/models/s3，B3/P|ESPDet-Pico 224×224 INT8，Flash rodata，复用 RGB 串行。VIS01 的 MODEL_INVENTORY.csv、espdl_metadata.json 与历史双模型实验，当前链接见日志|
|4 ROI|M vision_core/roi.{hpp,cpp}、vision_state.cpp，默认视觉|半开 [0,160,320,240)，置信度 0.6、重叠 0.2。主机 parity 通过，现场阈值待标定|
|5 融合|B behavior_core/behavior.cpp、tools/vis03/{device.cpp,runtime.hpp}，B3/P|VIS02 算法，VIS03 端侧挂接，主机模拟通过，真实同步和标签缺失|
|6 双秤|M hx711/weighing_task.cpp，F/S/B3/P|H04 E 原始、F 校准实板记录。S 系列删写入只加载，非通用 HX711 开关|
|7 双温湿度|M environment_uart/uart_sensor.cpp、system_state/system_state.cpp，environment_uart|ROOM/TANK，历史 H03-C、H04 实板。旧 I²C SHT40 路径关闭|
|8 OLED|M peripheral_i2c/peripheral_task.cpp、ssd1309.hpp，ssd1309|SSD1309 历史 H03-C 实屏，联网与双秤全开未测|
|9 ADS1115|M board/board.hpp，Deploy|仅资源登记，无本次可用采集驱动、无板测，不能证明舵机轨压|
|10 GPIO1|M servo/power_only.cpp、tools/act04/usb_r2.cpp，ACT04，A tools/act05/pcb.py|台架历史 R3 有响应和异常。A 复用 ACT04，预检未授权。S/B3/P 只保持低|
|11 GPIO2|M tools/actuator01/fw/pwm.hpp、tools/act02c/usb_r2.cpp、tools/act04/usb_r2.cpp，各自 build.sh|ACT01/02C/04 独立诊断。历史数字测试见 docs/act04.md，不证明带载动作。P 无 PWM|
|12 MCPWM|M tools/{act02c,act04}/capture.cpp，台架|捕获 GPIO2 数字边沿，非机械反馈。P 未链接，整机并发未测|
|13 Wi-Fi|M network/{station,network_task}.cpp，network|STA，S14R 实板与 H02 C 恢复记录，P 无凭证|
|14 MQTT TLS|M onenet/cloud_task.cpp、time_service/time_task.cpp，network + onenet|历史 S14R 鉴权，P 链接，无本次云连接|
|15 OneJSON|M onenet/{protocol,controller}.cpp，onenet|历史属性确认 12/12，主机解析通过。远程和真实回执未验|
|16 USB|M debug_transport/debug_transport.cpp（usb）、network_monitor 文本、tools/demo01/sense/sense.cpp（S），B device.cpp|不同所有者。历史 USB 文本和台架 @B 有记录，B3 混流仅模拟|
|17 JPEG|M vision/vision_task.cpp、tools/demo01/sense/{stage.py,sense.cpp}，S|USB 图像路径有源码，B3/P 去掉拍照回调和缓存，未实现本轮云图传|
|18 Controller|M feeding/{controller,feeding_task}.cpp、flap_port.hpp，feeding|正式源码受门控，P 不链接。D tools/feeding/tests/session.cpp 使用模拟端口与临时 flap.patch|
|19 四来源|M system_state/feeding_state.hpp、feeding/controller.cpp，D tools/feeding/tests/{sim,bridge}.py|端侧有来源和决策，D01 批次优先级仅模拟，定时器在 C 主机。无实粮闭环|
|20 Windows|M tools/demo01/{start.bat,app.py,data.py,web/}，A tools/act05/check.py，D tools/feeding/manual_transfer/{collect,field}.py|DEMO-01、预检、采集分立。预检有用户回传，D02 仅离线验证。W1 交接包另列|
|21 微信|C tools/iot/miniprogram/app.json、pages/{home,feed,plans,history}.js、services/config.js|用户报告四页运行，本轮 Node 模拟 wx，未跑开发者工具或真机|
|22 服务端|C tools/iot/backend/{server,store,d01,cloud,vision}.py、start_d01_host.sh|Windows/Linux 本机代理，MOCK 8765、D01_HOST 8766、ONENET_LIVE 8767。用户报告 SSH 模拟通过，本轮 Linux 回环、模拟和重放，未验证 LIVE|

历史依据见 [项目状态](../project_status.md)、[S14R](../onenet_board_test.md)、[H04-B](../h04b.md)、[Deploy](../deploy_h02r_h03a.md)、[ACT04](../act04.md)。本地另有 logs/h04b-field-summary.txt、logs/act06/review-record.md 和 handoff/20261230/{B/VIS03-*,D/D02-FW_*}/RESULT.md。现场原件不入库。
