# W2 现场交付与恢复

仅限受保护工作站。项目根下 logs/int01b-field/W2/ 为正式私有目录，模式 0700，文件 0600。ZIP 含敏感固件，未加密，只能通过受控通道传给现场 Windows。公共包位于集成工作树 dist/integration/。各包含 app.bin、release_manifest.json、SHA256SUMS、独立校验、身份检查、采集、统计、部署及 README。PRIVATE 另带 D02 绑定 profile。无私有头文件、原始密钥、ELF、MAP、NVS 或现场备份。

|私有 ZIP|SHA256|
|---|---|
|PetFeeder-INT01B-CORE-PRIVATE.zip|cf06504eef21ceeed5b8e02ae8e4c8832c1e8b3b19d8749f3176bc62dcb4cba7|
|PetFeeder-INT01B-FULL-PRIVATE.zip|56810d2f2eed90d7fefa1e72a418804f5aea4410c83eed17f83ecbac2ff5ce3d|

## 构建和验证

C_SOURCE 为 handoff/20261230/C/C04L_R2_20261230_021455/wt，C_TOOLS 为 handoff/20261229/C/C02L_20261230_004847/wt，INT_ROOT 为 logs/int01a-wt。所属分支依次为 task-c/sense-iot、task-c/iot、task-00/integration，共用项目根 .git。源 1af36fb，工具 d7bbec5e0958ed9a1be92bbd0f1dae58b73e1569。由 INT_ROOT 调用 C_TOOLS 下 tools/w2/handoff_private.py --source "$C_SOURCE" --target "$INT_ROOT" 依次 --check、--apply、--check，缺失数 2 → 0。原 CA 相同保留。两份新增头 0600 并通过忽略、绑定、权限、设备范围及过期时间检查。TLS 使用仓库根 certificate.pem。配置到期 UTC 2027-01-05T18:51:39Z，需在到期前维护。不要将私有构建日志放入 Git。

私有构建在干净提交用 umask 077，独立 TMPDIR/XDG_CACHE_HOME，禁用 ccache，bash tools/integration/build.sh FULL private -w2 和 CORE 同参，输出 firmware/petfeeder/build/int01b/private-{FULL,CORE}-w2。重建须使用全新后缀。公共构建在隔离干净同提交副本仅提供公有 CA 和托管组件，运行 bash tools/integration/build.sh FULL 或 CORE。工具 tools/integration/package.py 接受构建目录和该次构建日志，私有版额外传入 D02 受保护 profile.json。只创建新目录，不覆盖既有候选。

## 部署门禁

1. 先验证外部 ZIP SHA256，再运行 verify.bat。选 CORE 先建立双秤、环境与云链路证据，FULL 用于视觉联合验收。仅支持 W1 SENSE 直接到任一目标，两个候选间通过单独批准的回退和重新核验切换。
2. W1 rev400 ZIP 为 73154a96b2c470f4f0828b3b06925c51b5f9a68b27904197bfee1b93fb850ae0。W1 SENSE 候选 APP 为 2955632 B，dd22bd2d53b5c74630bc940d32881ec206f2ba475101e1fe6d5f7dbca92a4c65。实际安装回执与安装后完整 factory 摘要尚未回传。原 W1 factory.bin 为安装前 ACT04。独立采集和归档提交 948bb41、12773da 未用于固件构建。
3. 默认 approved.json 全空。须核对 D 的原始 verified.json 与其独立摘要，实装 APP、现场启动程序、目标 PRIVATE APP 和可选的安装后 factory 白名单。保留实装回执与源应用两项独立验证。无回执时 preflight 在打开串口前 HOLD。Windows 需 Python 3.10+、pyserial 3.5 和 esptool 4.14.0，现场按包内 README 操作，须 D 释放独占、总控授权、断开 B 和舵机。禁止自动重启及盲目重试。
4. W1 约定保留 ACT04 启动程序，候选长度 22272 B，SHA256 a255ebfca31356cc7d5b7388e8b69328664c4c39f7e6ca31fea1f339a9f40b50。实装值待读。新构建的启动程序二进制摘要不同，见发布清单。候选均为 ESP32-S3 DIO 80 MHz 16 MB，分区表 0x9000 前 3072 B 摘要 0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e，检查剩余 1024 B 全 FF。NVS 0xa000 长 0x5000，PHY 0xf000，factory 0x10000 长 0x7d0000。静态布局兼容，实板启动待验。没有更新 Bootloader 的依据。
5. 身份、Flash、保护模式和来源核对后保留整个启动区、分区、NVS、factory 本地备份及摘要。仅 app-only，回读比较 APP 全字节和受保护区域。失败保留现场。回退仅从已知 PRIVATE APP 恢复同板 W1 应用。禁止按整分区恢复或覆盖 NVS。短应用回退后不得把板卡按公开资产处置。
6. ACT06-R1-CORE-candidate.json 和 ACT06-R1-FULL-candidate.json 仅是脱敏候选，禁止登记为已安装。readback.json 保留启动待确认状态。获准启动后独占采集 120 秒，核验 boot_id、reset、引脚与 Rev7/12 有效样本。ACT06-R1-installed.json 含源、目标、回读、范围、实板分区表、启动程序、版本和启动状态。版本来自已回读 APP 描述符。在线及 ACK 分别标记，仍应查阅完整窗口统计。没有现场回读前不生成真实回执。
