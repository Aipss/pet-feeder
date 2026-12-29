# INT01-B 端侧协议与 W2 统计

## 采样及只读接口

weighing 独占两个 ADC，保留 vTaskDelay(1) 和原滤波。hx_deploy_f 中的版本、CRC、通道及标定修订须有效，Hopper 7、Bowl 12。每轮各取一次 snapshot，system_state 在重量锁内成对复制，读取副本分别在 750 ms 失效。VIS04 每次 emit 和云任务每轮 read 各取一次共享数据，二者时刻不同，不能假定各自最新值属于同一采样。用 boot_id 和两路 sample_ms 对齐。OneJSON 同一 Snapshot 产生数值、有效性、PAIR 和 STAMP。UTC 由已同步时钟扣除样本年龄，失效时间标记发现时刻，省略无效数值。端侧原采样时间保持不变。

tools/integration/status.hpp 的 StatusView 仅在当前调用内有效。VisionReport 保留 raw 和 fusion，原始帧与融合帧不一致时当前行为失效。最新事件在临界区整体复制，behavior_view(event.result) 与无参接口使用同一映射，保留推断时状态。@S1 另作实时有效性重查。行为不能触发或阻断投喂。后续动作只经 feeding 仲裁到 dispense，再到唯一 Actuator。request_id 与 command_id 分开，boot_id + ticket 关联，受理和完成分开，STOP 幂等，STOP_UNKNOWN 需核查，复位未完结记 INTERRUPTED，禁止自动重发。

## USB 与 VIS05

IDF 控制台 UART0 和现有 USB Serial/JTAG 次出口复用，未安装新驱动。W2 生产者使用零等待队列，主循环输出。ASCII 行以换行结束，@ 帧末尾有单独的 #。脚本 tools/integration/windows/logs.py 提供 parse(bytes) 和 records(iterable_of_bytes)，命令 py -3 -B logs.py --file rx.bin。超过 1024 B、未知类型、截断和无结尾行丢弃。合法非有限测量转 null。输出 JSONL，原始接收时钟不参与计算。

@V4 空格顺序如下。首行为字段表，次行为合成示例，非实测。

```text
@V4 boot_id seq frame_id captured_ms inference_completed_ms behavior_completed_ms bowl_sample_ms bowl_weight_g bowl_valid bowl_stable bowl_revision hopper_sample_ms hopper_weight_g hopper_valid hopper_stable hopper_revision vision_valid pet_detected pet_in_roi_raw pet_present behavior_valid rule_a_state rule_b_state rule_a_reason rule_b_reason failure skipped vision_reason #
@V4 77 9 42 2800 3020 3041 3000 2.000000 1 1 12 2980 120.000000 1 1 7 1 1 1 1 1 2 0 0 16 0 2 0 #
```

- boot_id 是本次启动的随机 32 位标识，W2 sid 用同值八位十六进制。seq 每个事件递增，包括失败。frame_id 在 JPEG 成功解码后递增，捕获和解码失败可能重复前一编号。按启动段、seq 和 frame_id 定位。序号按 uint32 模 2^32 差分，跨启动不相减。skipped 是主循环降频跳过的累计事件。@S1 lost 是排队、截断或本地输出错误，offline 是输出时 USB 未连接的次数，均无法测量主机实际接收数。
- 时间为 ESP32 自启动 esp_timer_get_time 的有符号 64 位毫秒，微秒向下取整。负值表示该事件缺失。captured_ms 来自相机帧时间戳，cam_hal.c 的 cam_start_frame 启动 DMA 和 VSYNC 后记录，并非曝光时间。inference_completed_ms 在 dog.run 返回后、复制结果与 ROI 之前。behavior_completed_ms 在 observer.update 返回后、发布事件前。bowl_sample_ms 和 hopper_sample_ms 为各通道原始采样时刻。时钟倒退、重启或 failure 非零均不跨段计算。
- failure 为 0 正常，1 捕获，2 解码，3 推理结果错误，4 初始化。pet_detected 是原始检测，pet_in_roi_raw 是当帧 ROI，pet_present 是多帧确认。vision_valid=0 时解析器将 pet_present 设为 null。行为 0 UNKNOWN、1 NOT_EATING、2 EATING。behavior_valid 仅对应 A，B 独立，原因码见 behavior_core/behavior.hpp。示例 B=0 且原因 16 表示窗口不足。示例从采集至推理 220 ms，至判定 241 ms。VIS05 按成功帧、有效视觉和有效行为筛选，分别使用 capture_to_inference_ms 和 capture_to_behavior_ms，报告 sequence_delta 缺口、未知及失败率。每 400 ms 最多保留一个最新事件，不能还原所有帧或保证无采样偏差。
- @D1 保持 tools/demo01/data.py 的 36 个值，含原始 ADC、校准值、独立时戳、引脚、检测及双环境。@S1 约每 2 秒采集连接、复位、错误、上报、帧和推理计数、UTC、故障和环境有效性。完整顺序见 logs.py 的 FIELDS。W2 MEM 含 stage、task、stack 余量、free、min、largest、psram、psmin、dma、fail、size、caps。BOOT 给出 reset 和 watchdog。没有收到日志不能据此判断设备离线。

## OneNET 与 W2-A/B

已编码 hopper_weight_g、bowl_weight_g 和对应的 *_weight_valid，environment_valid、temperature_c、humidity_rh，vision_valid、有效时的 pet_present，fault_active、fault_reason、time_valid 等。故障只涵盖既有控制器语义。稳定性可从 PAIR.hs/bs 和 @D1 取得。双路稳定、修订、料仓温湿度、行为及其有效性、时延未映射，交 C 核对物模型，不复用其他标识。WiFi phase 5 表示 IP 在线，云 phase 6 表示已订阅，mqtt_connections 累计收到连接成功事件。TLS 失败、重连和超时分列。网络在线不代表数据有效。

下列是 W2 标签后面的字段，按键名输出。MSG、PAIR、STAMP、PLAN 以 sid 和独立 OneJSON id 关联。id 启动随机起点单调增加，另有事件可能占用编号。PAIR.seq 仅为属性尝试次数。

```text
PLAN sid id reason due now next
STAT sid ms due ps pt pc es et ec retry fail timeout dup late other disc reset_due
MSG sid id ms utc stage code retry
STAMP sid id hu bu utc encoded
PAIR sid id seq hv bv hs bs hr br ht bt hg bg
NET reconnects mqtt lost attempts submitted accepted rejected timeout
```

- onenet 单任务约 100 ms 轮询。空闲周期 10000 ms，活动配置 1000 ms 在本版不可达。首发、重连首发和提前的状态变化归 EVENT，正常到期归 PERIODIC，同时发生优先到期。这里 EVENT 指额外属性事务，独立故障事件主题不参与。原调度每次尝试都把下次期限移到 now+10000。PropertyAudit 从云任务首次轮询建立镜像期限，提前重排记 reset_due，未到期即被重排的期限不算计划到期。持续断网或循环暂停期间按已过期限累加 ps，不触发补发。若到期恰逢重连首发，该次归 EVENT，漏掉的周期保留。此口径随真实调度移动，不等于固定墙钟窗口数。
- ps/pt/pc 分别为周期到期、成功入队、唯一应用确认成功，es/et/ec 为额外属性事务的对应值。SUBMIT 仅表示入队和登记，code 为 MQTT packet ID。@S1 broker_ack 是 PUBACK。MSG REPLY 为过滤后在 8000 ms 截止前匹配的首次应用回复，code=200 才成功。FAILED 含编码、无空位或入队失败。断线清理计 disc，未收到应用回复超时计 timeout。应用无重试，retry=0。MQTT 库内部 QoS1 重发、物理发包次数、断开期间丢失的回复均 UNKNOWN，不能额外算样本。
- 过滤保护未变，额外 MSG UNMATCHED 只供观测。最近 8 项有界历史保留未完结事务，已回复重复计 dup，超时后计 late，未匹配、已断开或淘汰计 other。五类统计只涵盖设备成功解码并送入匹配器的属性回复。真实重复与迟到总数可能大于可识别数。
- 分别记录 W2-A 正常与 W2-B 断网恢复，另对整个启动段统计。运行 py -3 -B stats.py run.jsonl --start 20000 --end 80000，以两条 STAT 的 (起,止] 为窗口，保留止点后至少 8 秒。主比例为窗口内 PERIODIC 的去重成功 ID 数除以 Δps。按 PLAN.now 归属并跨窗口查找 REPLY，Δpc 仅作到达计数。无计划或覆盖不符输出 null。核查丢弃、断帧和尾窗，丢日志时仅作观测下限。跨重启分段，不能将变化上报填入周期分子。
