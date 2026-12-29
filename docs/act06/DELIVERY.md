# ACT06-PREP 统一交付 · 2026-12-30

覆盖 ADDENDUM-01 与 ADDENDUM-02。OFFLINE_VERIFIED。READY_FOR_W3 仅限总控安排后的原板恢复与预检；WINDOWS_UNVERIFIED、HARDWARE_UNVERIFIED。COM17 归 D，未访问设备，未签发许可，真实执行器 REAL_LOCKED。

## 使用以下版本

|用途|Task A 工作树相对路径|SHA256|
|---|---|---|
|D 线接口，含事务扩展|dist/act06-add02/PetFeeder-ACT06-Actuator-Interface.zip|0a80905f34ad3d603e5f03fb3a63396baffb274c00ab542d2f987e3df61de60b|
|W3 Windows 恢复工具|dist/act06-prep/PetFeeder-ACT06-W3-Recovery.zip|5702ab5d59e505e572f9cfd9c5c6256cb8a1527ec3a737af845f1481299e303f|

归档 dist/act06-prep/workstation 只留工作站。旧接口同名包留档，交付 D 时选 act06-add02。原恢复提交 20acefe，接口提交 2911b03。新检查器只在工作站审计 C 的离线候选，不改这两个包或注册表。完整文件清单和补丁在 logs/act06-final/。

## W1 与 W3

handoff/20261230/D/W1_TOOLS/ 未同步，目录状态 W1_ARTIFACT_PENDING。正式包另在项目根 logs/act06-input/PetFeeder-W1-rev400.zip，130466 字节，SHA256 为 73154a96b2c470f4f0828b3b06925c51b5f9a68b27904197bfee1b93fb850ae0。正式源码与 14 项清单已核验。W1 先生成 BACKUP.sha256，写后核对才生成 verified.json。未取得 Windows 实际 W1 成功目录。不能以工具存在推定换版成功。

|当前 APP / 目标|ACT04|SENSE|SENSE-IOT|
|---|---|---|---|
|ACT04|验证后跳写|离线双向已测|拒绝|
|SENSE|离线双向已测|验证后跳写|拒绝|
|SENSE-IOT|拒绝|拒绝|拒绝|
|未识别|拒绝|拒绝|拒绝|

SENSE-IOT 双向仅在模拟注册后与 ACT04 测通。若 W2 已部署未登记私有版本，当前 W3 不允许执行恢复，不能将实板内容登记为可信镜像。注册接口和模板见 [registry.py](../../tools/act06/registry.py) 及 [字段清单](../../tools/act06/SENSE-IOT.template.json)。需原始发布物、具体构建、配置和独立批准。不得把 C 的 Windows 工具 ZIP 当作固件 ZIP。

实际 W3 须核对 W1 成功备份与 W2 交接、原板身份、当前白名单源 APP、引导、分区及回执。写前保存当前备份，仅在 0x10000 写目标 APP，回读真实长度，比对包含当前 NVS 的非目标扇区。启动后须独立复核 Rev7/12、网络配置及新 boot。见[兼容性说明](W3_COMPATIBILITY.md)和[现场操作卡](W3_WINDOWS.md)。

## W2 新增证据

C04-L-R2 外部清单与工具压缩包按其 SHA256SUMS 核对。C05-L CORE 只取得离线构建的自带清单。三个构建均为 OFFLINE_NO_CREDENTIALS、deployment_approved=false。C04 工具 approved.json 各条目为空。原始文件未复制到交付包。

|候选|源提交|APP 字节|候选摘要前 12 位|
|---|---|---:|---|
|C04 CORE|d5a98e7|959936|053c9f002888|
|C04 FULL|d5a98e7|3621616|d156ee584c83|
|C05 CORE|c0889e7|961296|947d0c4f7690|

表中前缀仅用于报告。实际检查全部 64 位摘要、长度、ELF、芯片、分区、bootloader、sdkconfig 与组件开关。三个候选分区均与 ACT04 相同，ESP32-S3 DIO 80 MHz、16 MB，bootloader 文件均不同，未证明实板引导兼容。候选始终 UNREGISTERED。同名 CORE 不能互换。

新增 [audit_w2.py](../../tools/act06/audit_w2.py) 只读核验指定离线构建。用 python -B tools/act06/audit_w2.py 外部清单路径 构建目录。构建内清单只能核对内部一致性。三个候选核验通过，六种异常输入均拒绝，包括私有分类、批准标志、执行器启用、错误地址、配置标志不符和 APP 变动。结果在 logs/act06-final/{CORE,FULL,C05-CORE}.json 和 guards.txt。

### 启动后的数据保护

- C04 和 C05 的 components/hx711/weighing_task.cpp:102–129、151 起检查 hx_deploy_f、Hopper 7 和 Bowl 12，版本不符标为无效。写入分支受 !CONFIG_PETFEEDER_SENSE_IOT 限制。标定记录结构与 ACT04 一致。联网远程命令开关未启用。
- components/network/network_task.cpp:91–122 的 nvs_flash_init 失败后返回。Wi-Fi 设置 nvs_enable=0 和 WIFI_STORAGE_RAM。这个设置不保证整份 NVS 在启动后逐字节不变。
- 三份 ELF 均含 esp_phy_load_cal_and_init、nvs_set_blob、nvs_commit、nvs_erase_key，未发现 nvs_flash_erase、nvs_flash_erase_partition、nvs_erase_all 符号。ESP-IDF 5.5.4 components/esp_phy/src/phy_init.c:705、733–745、822–849、920–943 显示射频校准读取失败或校验失败时可能向 phy 命名空间提交新的校准数据。没有证据表明该路径主动删除称重标定，未发现应用级清库或称重迁移路径。
- W3 写前到回读后要求当前 NVS 字节一致。复位后的变化需另查键及功能证据，不允许直接回写 W1 旧 NVS。

## D 线与实验准入

D 2282a88 保留原 command(command,ticket)、last_ticket、last_result 和 250 ms ACK。按 boot 与票据查询，动作 ID 去重，STOP 独立票据，缓存 32 条，复位未完成事务由 D Store 恢复。上层重传需提供原动作 ID，不可盲重调旧入口。[接口与编译命令](../../tools/act06/interface/ACTUATOR_INTERFACE.md)、[事务](../../tools/act06/interface/TRANSACTION_SEMANTICS.md)、[映射](../../tools/act06/interface/RESULT_MAPPING.md)、[复位](../../tools/act06/interface/RESET_RECOVERY.md)。

既有证据 logs/act06-add02/tests-4.9.txt 与 rerun.txt 记录 31/31 恢复与审核用例、两份增量要求的 C++ 场景及真实控制器主机联调通过。没有实板结论。

已归档 USER_OBSERVED 静态检查。未验证动态轨压、启动电流、U3 输出与物理停转。R1 零态检查无法安全固定表笔，启停越限和 U3 完好性依据仍不足。保留 B 和舵机拔离、机械空载、可立即断 B、禁止重动。无新增原 PCB 消除风险的依据，运动 HOLD。见[电气审核](ELECTRICAL_REVIEW.md)。

W3 分项估算仍为资料 3–5 分钟、当前镜像 3–6、必要时恢复 4–8、预检 2–3、审核 3–5、获准单次运动 2–4、归档 2–3、备用回切 7–14。含获准动作的总预算分别为 15–26、19–34、26–48 分钟。当前拒绝运动，减去对应动作时间。上述预算不包含未注册镜像的准入工作。
