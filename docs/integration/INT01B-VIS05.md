# INT01-B 与 VIS05 采集交接

适用于 7946462628250883f25ce642083385d66a87f3c8 的 W2 PRIVATE 包。与 B 线已验证的 5bbca48 对比，@V4、@D1 的格式、参数顺序、取时和发布路径均未改变。integrated.cpp 仅增加两个 W2 网络日志白名单项。无需重刷、增加 USB 任务或启用实验缓存。

|能力|FULL|CORE|
|---|---|---|
|@D1 36 个值|双路称重、双环境、原始检测和匹配时的模型用时|双路称重和双环境。视觉无效，推理耗时不可用|
|@V4 28 个值|最新行为事件，保留 UNKNOWN 和失败|不产生，行为及视觉指标不适用|
|@S1、W2 BOOT/MEM/MSG/STAT|启动标识、运行时间、丢弃、相机和网络|同一格式，相机、推理和行为计数不作观测结果|
|版本、APP SHA256|来自本包及同次安装回读|相同核验要求|

## Windows 单读者操作

FINAL-R3 已内置相同的原始采集能力。用 switch.py startup 或 switch.py capture，见 [最新操作说明](../../tools/integration/w2_final/README.md)。不额外复制旧附件。

### 以下仅供初版归档复查，禁止用于 FINAL-R3

仅限正式授权、D 释放 COM17、已完成本包 app-only 安装和回读后。原部署 ZIP、SHA256SUMS、D02 绑定和 approved.json 保持原样。先在工作站核验附件 ZIP 的独立 SHA256，再把 vis05_capture.py 放到对应解压目录的 logs.py、switch.py 旁。用受限、非同步的本地目录，Python 3.10+ 和 pyserial 3.5。原安装和白名单流程见主包 README。附件仅用于接收，不执行安装、复位或回退。

1. 首次启动证据采集时用下面第一条命令代替原 switch.py startup 命令。板卡已可枚举且获准启动时尽早开始。工具沿用身份预检、启动授权确认和 switch.finish，结束后才生成原格式的安装回执。不要同时运行 D02、串口监视器或其他接收器。
2. W2-A 和 W2-B 可用第二条命令连续记录，分别记下板端窗口边界。需要单独文件时另起采集。保留统计窗口后至少 8 秒。单次最长 3600 秒。采集不依赖云在线。
3. 协议字段和时钟定义见 INT01B-INTERFACES.md。仅在 COM17 已成功打开后开始记录，早于打开、USB 断线或设备未发送的字节无法补录。boot_marker_seen 只指看到 W2 BOOT，不能证明启动全过程完整。连接中断保留原片段，重新核验身份和版本后另开新片段，禁止跨启动直接拼接。

```powershell
py -3 -B vis05_capture.py --startup --exclusive --seconds 120
py -3 -B vis05_capture.py --exclusive --seconds 600
```

每次新建 VIS05-日期-时间 目录。monitor.log 为收到的未过滤字节，含启动行、混流和残帧。records.jsonl 保留已解析行和设备时间，含 @S1 的 boot_id、ms、lost、offline、skipped，@D1 的 ms、drops，以及 FULL @V4 的 seq 和 skipped。source.json 关联构建提交、版本、APP 与回读 SHA256、偏移、长度及回执摘要。它依赖当前目录的安装记录，无法发现此后经其他工具进行的换板或重刷。capture.json 记录原始日志 SHA256、字节数、解析行数和结束标记。complete 只表示读取循环正常结束。所有原始记录可能含身份或启动信息，按私有资料管理，禁止直接上传 Git 或公开分享。保留原件，对外仅提供核验后的脱敏副本。

## Linux 离线分析

使用 B 线 014a74d51f88052480d9de699f0d49f628c3190a 的 tools/vis05。将 J 指向该目录。每个启动段使用独立新输出路径。从原始 monitor.log 分析，勿把混合 JSONL 当作标准行为输入。CORE 仅解析 D1，无 V4.csv 时不执行行为统计。

```bash
python3 -B "$J/analyze_latency.py" monitor.log timing
python3 -B "$J/behavior_stats.py" timing/V4.csv behavior
```

VIS05 按 @V4 后的 @D1 匹配 frame_id、captured_ms、有效位和非负模型微秒数。@D1 的模型用时为两次 run 耗时之和。端侧时间差只用同一启动的设备事件，T_post_inference 包括 ROI、发布等，不能等同纯融合耗时。原始日志保留全部收到的行，固件 400 ms 最新事件降频仍会丢失中间帧，按跳号和累计丢弃报告覆盖。行为有效和阴性必须分别解释。
