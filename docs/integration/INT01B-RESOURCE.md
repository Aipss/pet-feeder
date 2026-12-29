# INT01-B 资源与镜像审计

## 链接与文件口径

IDF 5.5.4，单位 B。IRAM 为 DIRAM 内 .text 与 .vectors，DRAM 为 .data 与 .bss。DIRAM 链接容量 341760，factory 8192000。

|镜像|idf.py size 合计|APP 文件与回读|factory 余量|IRAM|DRAM|DIRAM|静态余量|
|---|---:|---:|---:|---:|---:|---:|---:|
|FULL PRIVATE|3633347|3633456|4558544|115651|81236|196887|144873|
|FULL PUBLIC|3633191|3633312|4558688|115651|81236|196887|144873|
|CORE PRIVATE|966071|966192|7225808|97607|54384|151991|189769|
|CORE PUBLIC|965919|966032|7225968|97607|54384|151991|189769|

W2 计数增加 208 B 静态 DIRAM，未增加任务或动态分配。FULL 相对 C 历史 196183 B 增加 704 B。FULL PRIVATE 比公共文件大 144 B，CORE 大 160 B。最终 BIN 各自单独计算摘要。链接合计不含全部文件头、校验和、对齐及摘要开销。

|私有构建组件排名|FULL|CORE|
|---|---|---|
|1|esp-dl 1426895|net80211 147093|
|2|dog_detect 500902|lwip 98190|
|3|cat_detect 499462|esp_timer 84615|
|4|net80211 147257|mbedcrypto 83950|
|5|esp_timer 143054|pp 64595|

前十项及具体段表见 evidence/int01b-releases.json，实际构建目录保留 components.txt。排名按组件总字节，模型静态数据和执行时张量须分开看。

## 历史 16 B

实读 C 交付和 INT01-A 的 d5a98e7 复现文件。C 的 CORE/FULL 为 959936/3621616，总控复现 959920/3621600。两组 esptool 校验全部有效。C 嵌入的 PEM 为 1200 B，有 20 处 CRLF，复现 PEM 为 1180 B，使用 LF。DER 的 SHA256 均为 7de9bc4c1aed01344667645678d449741210b17049489838bf637953b3e90117。链接图 certificate.pem.S.obj 含终止符为 0x4b5 与 0x4a1。对齐后首段长度 CORE 为 139932 与 139916，FULL 为 1221056 与 1221040。其他段的拆分移动抵消，四个文件最后一段后均有 3 B 填充、1 B 校验和及 32 B 摘要。差异来自构建输入换行与段布局，不能截尾。

新 FULL PRIVATE 在末段后有 3 B 零填充，CORE 有 15 B，随后 1 B XOR 校验和。内嵌 SHA256 覆盖 [0,3633424) 和 [0,966160)，文件 SHA256 再覆盖最后 32 B。esptool 4.14.0 image_info、独立段解析和 IDF 构建清单均与实读文件一致。只以完整 BIN 在 0x10000 写入和等长回读。底层扇区擦写向 4096 B 取整且限定在 factory 内，不能把扇区补齐或分区尾部算进 APP 摘要。

## 并发与动态风险

- Deploy 引脚为 OLED SDA/SCL 41/42，环境 UART RX 38/39，Hopper DT/SCK 40/21，Bowl 47/14。1 为禁止供电的低电平，2 下拉输入。FULL 仅使用相机 XCLK，未启用执行器 LEDC 或 MCPWM 捕获。保留原摄像头引脚检查、H04 和 WiFi/TLS 分配策略。无新 USB 驱动或 JPEG 调试链路。
- 栈字节与优先级为 weighing 6144/3 静态，vision 6144/5 仅 FULL，uart_environment 3072/2，environment 5120/2，sta 4096/3，time_service 4096/2，onenet 6144/2。main 栈 6144，MQTT 栈 6144、缓冲 1024。业务任务沿用原 xTaskCreate 或静态版本，无额外绑核。诊断覆盖业务任务及 MQTT 回调所在任务，SDK 内部线程没有逐个采集。
- 常驻日志队列数据 32×320=10240 B 走 PSRAM，控制块与锁另计。每次最多取 8 行，约 40 ms 调用一次。输出阻塞可拖慢主循环并造成丢弃，硬件和网络任务不等待 USB 队列。IDF 格式化、锁竞争及 USB 实际吞吐待测。单 JPEG 帧缓冲在 PSRAM，QVGA RGB888 解码像素理论 230400 B。双模型加载、推理工作区、DMA、WiFi、TLS 和队列峰值不能从 ELF 推出。
- 现场记录 BOOT、MEM boot、camera_before/after、models_before/after、first_inference、sensors_ready、startup、wifi_connect/ip、utc_ok、tls_before、mqtt_connected、first_post/ack、断线和重连。构造模型对象不保证完成所有惰性分配，应结合首次推理。@S1 给出摄像头累计帧、持有状态、错误与成功推理数。核查栈余量、internal free/min/largest、DMA、PSRAM、分配失败及重启。历史 S14R 最低内部 RAM 3859 B 仅供预警。本轮没有板上最低值或同板稳定性结论。发现分配失败、持续下降、异常复位或引脚异常即暂停实验。
