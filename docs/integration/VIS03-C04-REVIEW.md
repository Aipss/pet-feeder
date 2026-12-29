# INT01-A 运行路径与交接复核 · 2026-12-30

**保留 081bd3b 作为已构建基线。正式感知联网集成首选 C 的 SENSE-IOT-FULL 加 B 的独立运行版本。已接收 C 的 d5a98e7 用于独立验证，两档均可复现。尚未合并。** C 的 FULL 指带视觉的无动作感知版，和含供电、运动与出粮的 INTEGRATED_FULL 是两个不同目标。后者仍未授权。

## 已核查的版本

|来源|结论|
|---|---|
|B VIS03 081bd3b|正式集成树已包含。调用路径核对到生成源码、目标 ELF 及主机模拟|
|B VIS04 54ec0e2|独立克隆 task-b/vis04-standalone，父提交为 VIS03。只从该提交导出 tools/vis03 测试。其后 f6dc4ca 增加 W1 离线工具和说明，未改运行时，未合入|
|D 2282a88|与 VIS03 的 feeding、dispense、system_state、vision、vision_core、hx711、tools/demo01 无源码差异。两者可共用现有控制器及协议。D 的临时 flap.patch 未打入固件|
|A 20acefe → 2911b03|ACT06 新增主机 Adapter、Port、MockActuator 与 W3 恢复工具。追加启动批次和票据关联、STOP 与账本恢复测试，均仅模拟。实物仍锁定|
|C fd28056|本地 pet/task-c/iot 已指向该提交，覆盖上一轮远端快照。该提交对 main 没有 firmware 差异。task-c/sense-iot 已在核查期间提交 d5a98e7，父提交正是 fd28056。后续以新提交重建结果为准|

据总控收到的更新，产品级 HTTP 查询已通过，设备级 MQTT 认证仍在恢复。本轮未调用云接口。产品查询能读到历史值，不能证明本机已经上线或持续上报。

## 1. VIS03 到底在哪里运行

1. 原工程默认启动路径不会自动运行融合。tools/demo01/sense/stage.py 在独立 build/demo01-src 生成 SENSE，tools/vis03/integrate.py 再引入 behavior_core、device.cpp 与钩子。原工程、D02 现场包和上述生成副本须分开核验。
2. 生成的 main/app_main.cpp 先 demo_start。VIS03 在 USB 驱动安装成功后调用 vis03::start 初始化 boot/session。随后 vision::start 和 hx711::start 分别启动已有任务。USB 安装失败可能提前返回，VIS03 不具备独立运行条件。
3. vision/vision_task.cpp 的 vision_task 初始化相机和常驻 CatDetect、DogDetect。process_frame 获取一次 JPEG，解码一次 RGB888，依次运行 ESPDet-Pico 224 INT8 双模型，合并检测、evaluate_roi，再 publish_vision。system_state 在锁内更新 VisionStateTracker，5 帧中 3 次进入、连续 5 次未进入退出、2000 ms 过期。单帧检测、ROI 命中和多帧存在状态各自保留。
4. publish_vision 后紧接 vis03::emit。读取最新视觉和两路重量快照，记录捕获、推理完成、ROI、发布与融合时刻。Observer::update 调用 behavior::Tracker::update，按帧去重。相机初始化、取帧、解码、推理失败路径分别 emit 4、1、2、3，并使观察历史失效。推理与融合不提交请求。
5. Rule A 有效时以多帧在场且净碗重严格小于 5 g 为 Eating。Rule B 使用约 3 秒前的样本、下降至少 2 g 和干扰保护，有独立的未知状态及原因。两者是规则判断，不能作为真实进食标签。
6. main/sense.cpp 的 demo_tx 每约 400 ms 优先 @D1，读取融合有效性并可发 @B3X。其他循环调用 service 处理人工确认和 @B3。VIS03 关闭 JPEG 提交及相应图像缓存。@B3 为 CRC 保护的同步元数据，不携带照片。

## 2. D02 兼容性和 USB 边界

D 的 tools/feeding/manual_transfer/field.py 先保存原始 rx.bin，再识别 @D1 或历史 DATA。@B3 和 @B3X 不参与称重估计。使用 D 的原始 frame 夹具及 B 的 device_test.cpp 输出，13 字节分片注入 7 条 @D1、7 条 @B3、7 条 @B3X。核对 7 对重量记录、rx.bin 逐字节一致、B 解析器识别两次模拟丢失和失效状态。D02 的 27 项离线测试通过。见 [证据](evidence/coordination.txt)。

兼容范围限文件层。D02 只读，不发 VIS03 EMPTY，无法产生人工确认。@D1 的时间和字段不足以独立重算 B3，pairs.csv 也不会保留完整 B3。只让 D 持有串口，离线分析关闭后的 rx.bin。W1 原包不自动获得 VIS03。C W2 的 USB 文本不能假定能被 D02 解析。

## 3. 无人工确认的运行条件

|模式|无 USB 或超过 25 分钟|输出|
|---|---|---|
|VIS03 及 VIS04 EXPERIMENT_MANUAL|必须有当次空碗确认，断连或确认满 1500000 ms 失效。未确认时保留原始视觉，行为 UNKNOWN|实验路径含 @B3|
|VIS04 STANDALONE 候选|无需 USB 确认，使用原安装碗 rev12、已校准且稳定、raw_valid、weight_valid、无错误、有限非负且在范围内、ADC 非饱和和样本年龄 <750 ms。视觉仍须有效且新鲜。仓 rev7 不再是行为门槛，仍单独检查其称重状态|latest 单事件，service 直接返回 false，不发送 @B3。原生成版 demo_tx 仍有自己的 USB 路径|

B 的生成脚本使用 VIS04_MODE=STANDALONE，在视觉组件公开定义 VIS04_STANDALONE=1，并将 start 提前至 USB 初始化之前。**不要在 081bd3b 上仅定义宏或模拟人工确认。** 54ec0e2 仍是候选。固定安装条件需现场确认，健康检查不能感知物理碗是否在位。

## 4. 读取和缓存

* 只有 hx711/weighing_task.cpp 驱动两路 HX711 并 publish_weight。read_weight 在临界区内复制同一个 WeightState，出锁后独立执行过期检查。没有第二个 HX 采样器。
* VIS03 的 emit 每帧读一次双秤，read 每次读一次以复核新鲜度。demo_tx 的 @D1 自读一次后又通过 read 复查。非 @D1 循环每次 service 即使无事件也读一次，任务循环 vTaskDelay(1)。屏幕和云上报各自另读。存在重复内存拷贝与锁开销。VIS04 独立模式消除 service 读取，保留 emit/read 各一次。实测计数见 status_test.cpp。
* VIS03 Buffer 为 last 加 4 槽，1376 B，Observer 152 B。VIS04 独立版只存 latest 272 B 和 Observer，规则窗口仍归 B。上层不再创建队列或第二个 Tracker。按需调用一次 read，不能同时调 behavior_view 和 read。实时上报的当前碗重和融合样本的碗重需分别携带 sample_time_ms 与 sample_ms。
* 如果后续由 B 提供接收外部 WeightState 的读接口，优先复用同批快照并保留 inspect 的时效及标定检查。当前不绕过该复核。不同模块快照没有全局原子性。

## 5. 统一状态与控制权

本轮新增 tools/integration/status.hpp、vision_report.hpp 和 act06_host.hpp，仅供集成接入和回归，未改变现装固件。

|写入者|只读接口与职责|
|---|---|
|视觉任务与 system_state|VisionReport.raw 保留完整 VisionSnapshot，含 pet_detected、pet_in_roi_raw、pet_present、frame_id 和时间。未启用视觉的 CORE 使用默认 Disabled|
|B 的同一视觉任务|read_vision_report(raw) 复用调用者已有原始帧，仅读一次 vis03::read。fusion 分别保留两条规则及原因，behavior_state、behavior_valid、behavior_timestamp 映射 Rule A。原始捕获时间或存在状态不一致时融合降级 UNKNOWN，原帧保留。Result 缺少 boot/frame_id，只能用于同启动实时读取，最终请 B 补可核对的 boot/session/frame|
|D 秤、环境任务|StatusView 按 const 引用借用同次读取的双秤和 room/tank。各通道保留 valid、stable、校准、错误和采样时间。仅同步使用，不能排队或跨任务保存引用|
|C 网络、时钟、云任务|分别管理 network、time、cloud，属性确认、服务状态和动作终值独立。当前 W2 上报仍调用 read_environment，只取 room。tank 和行为字段需与 C 扩展合同|
|D 仲裁与定量事务|只有显式提交事件可填 submitted_id。feeding_requested 不从宠物、行为或 active 推断。result_matches 检查非零业务 ID 及 dispense_id 与事务号一致，终值还需核验 outcome、测量有效位和故障|
|A|ActuatorReport 仅观测。默认不可用，保留 boot_id、last_ticket、action_ticket、recovery_required、故障、复核、数字低、物理断电和位置证据。act06_host.hpp 拒绝 ESP_PLATFORM。模型许可和模拟反馈不可用作真实授权|

控制入口顺序固定为 feeding::request → feeding/feeding_task.cpp 的单槽及 Controller::tick → DispenseAdapter::submit（再次核查时间和取消）→ 私有 dispense::FeedingPort::request → dispense/task.cpp 的 inbox 和 Controller::start/tick → 唯一 dispense::Actuator。当前正式路径末端是 ServoAdapter 和独占租约。ACT06 的 Adapter 仅在主机测试替代该末端，context 传递单调时间和 feeding_id，经过 MockActuator 验证超时、停止、复核和关联号。D01 的 flap_port 临时路径不并接。真实版本尚需保留业务关联号到动作层、可靠停止、断电与闭合证据。硬件许可仍关闭。C 两个 profile 都不启用真实 Controller 任务。

## 6. 资源与 C 候选准入

B 独立工程的 before/detail/after.size、.bytes 与 .nm 复核如下，均非 W2 镜像。静态 DRAM 取 .data + .bss。

|字节|原 SENSE|VIS03 / VIS04 手动|VIS04 独立|
|---|---:|---:|---:|
|bin|2955632|2962672|2958704|
|相对原版 bin 增量|0|7040|3072|
|静态 DRAM|56716|58380|57164|
|相对原版静态增量|0|1664|448|
|DIRAM 总占用|143371|145247|143895|

没有新增模型、任务、取帧或显式堆申请。独立版相对手动版节省静态 DRAM 1216 B。S3 单翻译单元交叉编译得到 VisionReport 112 B、StatusView 48 B、ActuatorReport 48 B，示例读取函数自身栈 80 B，未含被调函数及调用者。测试标记数组只用于测量类型，无常驻分配。不能将这些数值直接套到 TLS 峰值。

先只读核验 C 开发中产物，再从已提交 d5a98e7 的独立干净克隆运行 C 原有构建脚本。下表为后者，ESP-IDF v5.5.4，esp_idf_size.ng、nm -C 和实际 bin 长度。两份 manifest 均为 dirty=false、OFFLINE_NO_CREDENTIALS、deployment_approved=false。早期工作目录两档 bin 各大 16 B，DIRAM 相同。不要混用哈希。

|C 离线产物|bin B|factory 剩余 B|DIRAM 已用 / 链接余量 B|已链接|
|---|---:|---:|---:|---|
|CORE|959920|7232080|151743 / 190017|双秤、UART、OLED、STA、SNTP、MQTT，无 vision::start|
|FULL|3621600|4570400|196183 / 145577|上述模块加 vision::start|

两档均配置 USB 次控制台及 MBEDTLS_EXTERNAL_MEM_ALLOC，未见 vis03、behavior、两个控制器或执行器实现符号。FULL 尚未链接融合。离线配置和链接结果无法证明带凭证握手可用，不能把 B 的 448 B 增量直接当成接入该版本后的实测值。

C 的 W2 已确认 CORE 跳过 vision::start、FULL 保留视觉及 W2_DIAG。两档配置均选用外部 TLS 分配和启动错峰，运行时实际分配待测。历史 S14R 内部最低 3859 B，不能证明 W2 余量。接收要求分三层。

1. **源码基线（已核对）**。取得基于 fd28056 的固定提交、构建入口、锁定依赖和无凭证清单。核对 H04 原保护、专用组合、标定只读和唯一 USB 控制台均由 C 维护。SENSE-IOT-CORE 与 FULL 的 GPIO1 保持低、GPIO2 下拉输入，无 PWM、舵机、远程动作及校准写入。保留旧离线回归。禁止沿用上轮 probe.sh 的临时生成逻辑。
2. **构建基线（已通过）**。独立干净工作树和独立 build 目录，按 C 冻结说明复现 v5.5.4 两档，保存 sdkconfig、map、ELF、分区、摘要与符号差异。确认 CORE 不启动视觉，FULL 只有一套视觉，两个目标均无执行器。核查真实使用的 PSRAM、DMA 配置和 USB 所有权。构建可通过时允许作为软件基线，仍不代表设备在线。
3. **板端放行**。另行授权、恢复登记、D 释放板卡后，先 CORE 后 FULL。每轮上限 120 秒或 240 帧，观察初始化、握手、首推理、稳态和一次重连的 internal/PSRAM/DMA free、min、largest、分配失败、双秤时效、任务栈及看门狗。记录 MQTT 认证、订阅、accepted 增量和新鲜属性。失败停测。当前无本轮板证。

## 7. 接收与合并顺序

已执行 git merge-tree --trivial-merge。共同祖先 5b5f471，081bd3b 与 d5a98e7 只有 firmware/petfeeder/tests/CMakeLists.txt 同行追加冲突。两边均在文件末尾增加测试。check_host_union.sh 在全新导出目录保留两段，native_sense_iot 和 native_behavior 均已运行，49/49 通过。这验证了主机端合并方案，不代表两个固件已同镜像运行。正式接收保留这两个测试段。

1. 本次固定 d5a98e7，后续更新时固定 C 新 SHA，核对 git merge-base、git diff --name-status fd28056...候选，和 081bd3b 以来的集成改动做路径交集检查。只接收提交，不复制工作目录、私有头和生成目录。若 C 从 fd28056 连续派生，接收新头即可，避免重复套 C04 补丁。
2. C 两档已在独立副本验证。保留 C 维护的 board、Kconfig、HX、main、USB 文本和诊断。尤其注意 C 也改动 vision_task.cpp，B 的生成脚本靠精确文本替换，不能直接覆盖该文件。
3. 确认 B 最终补丁基于 081bd3b，再引入其运行库，在 C 的 FULL 中单次初始化 start，保留 publish_vision 后 emit 和四条失效路径，保留 C 的诊断。仅接入独立模式的 device、runtime、behavior_core，不运行 SENSE stage、不引入 demo_tx、USB 驱动安装、第二控制台或人工确认。独立模式不会产出 @B3，如需同步日志应由 C 的唯一日志出口按需输出。
4. 在 C 的只读快照消费处使用本轮适配层，再比较 C 原版和接入版的静态、运行时数据。D/A 继续使用独立主机测试，禁止将模拟桥注册到板端。全部通过后才评审集成分支合并，当前未合并任何任务分支。

## 复现

在集成工作树中，B 指向正式根 handoff/20261230/B/VIS04-20261229T181556Z/wt。输出目录必须全新。可选 R3_FILE 指向已有本地历史日志，缺省会跳过一项。无串口、无联网。

```bash
export R3_FILE=$(realpath ../../logs/*215939*.log)
B=../../handoff/20261230/B/VIS04-20261229T181556Z/wt
out=firmware/petfeeder/build/coord/recheck
timeout 180 bash tools/integration/check_host_union.sh "$out-union"
timeout 240 bash tools/integration/regress.sh "$out" "$B"
source ~/esp/esp-idf/export.sh
timeout 45 bash tools/integration/check_target.sh "$out"
```

C 复现采用独立本地克隆，签出 d5a98e7，复制锁定 managed_components 并从根 certificate.pem 仅导出公开 X.509 证书至克隆根。在该克隆分别运行 timeout 450 bash tools/w2/build.sh CORE offline 和 timeout 450 bash tools/w2/build.sh FULL offline。未修改 C 的配置或保护。证据保存在 build/coord/{CORE,FULL,union}.log 与 c-repro/firmware/petfeeder/build/w2-offline-*。

另在 firmware/petfeeder/build/coord/host 全新 CMake Release 构建运行 ctest --timeout 15，48/48 通过。上述脚本的 run3.log、target3.log、host.log 保留在 build/coord，摘要见 [coordination.txt](evidence/coordination.txt)。未进行 B 与 C 同镜像链接、真实串口、真实喂食或宠物实验。
