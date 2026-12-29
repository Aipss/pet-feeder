# 原件与双向恢复

W1 原件 SHA256 为 73154a96b2c470f4f0828b3b06925c51b5f9a68b27904197bfee1b93fb850ae0。核对 w1.py:29–138、check_fw.py、W1.md，发布工具不含固件，通过 SSH 校验工作站后 SCP 取 dist/windows_flash 下 ACT04、DEMO-01-SENSE 两个原 ZIP 和 deploy-act04 的 act.pt、act.boot；对照 firmware/petfeeder/build/deploy-act04 和 deploy-DEMO-01-SENSE 的 petfeeder.bin。W3 已离线核对相同路径，包内不需要 SSH。未调用 W1 安装入口。

|源 / 目标|ACT04|SENSE|SENSE-IOT|
|---|---|---|---|
|ACT04|核对后跳写|允许|未注册拒绝|
|SENSE|允许|核对后跳写|未注册拒绝|
|SENSE-IOT|未注册拒绝|未注册拒绝|未注册拒绝|

未知源或目标拒绝。若源与目标不同但板上已经是目标，仍须验证 W1、身份、布局和完整目标，跳写。SENSE-IOT 模拟双向仅在测试内存注册表开放。正式接入用 SENSE-IOT.template.json 的字段清单和 registry.register_iot 审核原发布 ZIP、构建 bin、ELF、sdkconfig、分区及启动兼容性。独立审核启动 NVS 逻辑后在源码中登记具体版本、摘要和长度、ACT04 双向边并显式加入打包清单；禁止按板上读数登记，禁止动态载入外部白名单。不增加 SENSE 与 IOT 直切边。

|镜像|长度及末地址（不含）|SHA256|
|---|---|---|
|ACT04 rev400 profile3|3040736 / 0x2F65E0|18f0d567c646fb0168db831c619a0cf7696080fdc0b597b2878bb0b1cd0d1d40|
|DEMO-01-SENSE|2955632 / 0x2E1970|dd22bd2d53b5c74630bc940d32881ec206f2ba475101e1fe6d5f7dbca92a4c65|

ESP32-S3 DIO 80 MHz 16 MB。bootloader [0,0x9000) 需 ACT04 原件前缀，两个构建 boot 摘要不同，头配置相同。W3 不替换 boot，实际整段须匹配 W1 备份。0x9000 分区表 3072 B，填充 FF 至 4096 B。NVS [0xA000,0xF000)，PHY [0xF000,0x10000)，factory [0x10000,0x7E0000)。仅 APP 写一次，4 KiB 向上取整的末扇区尾部要求 FF，其后旧镜像残留不执行、不主动擦。回读实际长度和全片，比较全部非目标扇区，证明复位前内容一致。无法从相同字节反推所有物理写周期。

W1 在 %LOCALAPPDATA%\PetFeeder\W1\时间戳 下保存两原包、wrk.sha256、act.pt、act.boot、board.py、app.bin、installed.sha256（原 ACT04 写入小写 64 字符无换行）、可选 ACT05 回执、device.json、boot.bin、partition.bin、nvs.bin、factory.bin、recovery.txt。BACKUP.sha256 先于写入和 verified.json，后者须 old、sense 精确匹配且 nvs_unchanged_before_reset 为真。无此文件或缺项不视为安装成功。文件存在也不能证明复位后正常输出。沿用固定原包 board.py 的序列绑定摘要（只解析，不执行备份代码），核对 COM17、VID/PID、USB 序列绑定，再与 W1 原生 MAC 和 ROM MAC 比较。拒绝受保护配置。无自动选择备份、无自动重试。实际 W1 私有目录未取得，UNVERIFIED_ON_WINDOWS。

ACT04 和 demo01-src 的 hx711/weighing_task.cpp 均在 CONFIG_PETFEEDER_HX_CAL 下 nvs_flash_init 后以 NVS_READONLY 读取 hx_deploy_f 的 hopper/bowl。calibration_record.hpp 和 weight_channel.hpp 两版逐字节一致。Record 32 B，版本 2，内部标定版本 1，校验 CRC、通道和非零 revision。ELF 符号含 nvs_flash_init、nvs_get_blob，未发现 nvs_commit、nvs_set_blob、nvs_flash_erase、nvs_flash_erase_partition、nvs_erase_all 或主动迁移流程。不能据未启动的其他组件源码推定调用。IDF 初始化掉电恢复可能整理页，启动后数据需单独确认。W3 不回写 W1 旧 NVS，保护当前标定、网络配置、设备身份及审计；Hopper Rev7、Bowl Rev12 需 D 在感知镜像实读。ACT04 @B 不提供这两项。SENSE-IOT 未提供，启动迁移及擦除风险未验证。

保留 ACT04/ACT05 旧工具、回执、使用与故障记录。W1/恢复会使旧会话失效。W3 不调用旧 flash、不清除 .used。模拟成功不证明实板恢复、W1 完成或真实运动获准。
