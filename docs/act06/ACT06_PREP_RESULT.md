# ACT06-PREP · 2026-12-30

OFFLINE_VERIFIED。READY_FOR_W3 限总控排期后的恢复与预检。WINDOWS_UNVERIFIED / UNVERIFIED_ON_WINDOWS，HARDWARE_UNVERIFIED。真实运动拒绝签发。全程离线，未执行安装、探测、串口、复位、清锁或真实签发。

## 交付范围

- dist/act06-prep/workstation 为工作站私有长期归档。SHA256SUMS 70 项，包括原始 ACT04、R1、SENSE 和 W1 包、应用、ELF、引导、分区、配置、工具、公钥、审核与静态记录。原私钥只核对存在及权限，仍在原受保护位置。不得分发归档。
- dist/act06-prep/PetFeeder-ACT06-W3-Recovery.zip 用于原授权 Windows 工作站，SHA256 为 5702ab5d59e505e572f9cfd9c5c6256cb8a1527ec3a737af845f1481299e303f。包内 RECOVERY_MANIFEST.json 记录版本、转换、原件摘要与回执格式。原生 USB 序列与 MAC 仅现场比对，不进入包。详见 [PowerShell 操作卡](W3_WINDOWS.md) 和 [兼容矩阵](W3_COMPATIBILITY.md)。
- dist/act06-prep/PetFeeder-ACT06-Actuator-Interface.zip 用于 D 线主机模拟，SHA256 为 78ec355b1f6997db9c488b9b8ef19e700cd39b76cc4ca79a4bed51de4387695e。示例与独立测试不依赖项目；完整联调用 D 工作树原控制器。见[接口说明](../../tools/act06/interface/ACTUATOR_INTERFACE.md)。
- Git 仅跟踪工具、模拟测试、非敏感说明和静态反馈。发布二进制、身份、许可、真实请求、私有日志、备份及 NVS 均不提交。

## 实测边界

正式 W1 包及内部清单通过。两个正式 APP 以 W1 image() 解析通过，check_fw.py 核对原分区。ACT04 ELF c1dbb93de1d7463bedf528598782936d87829e4e5b4d2a46319e10a0dd4ef718。IDF v5.5.4、xtensa GCC 14.2.0，构建目录记录源版本 da2770a-dirty。未重建。未收到 W1 Windows 实际私有备份，无法判断换版是否发生。通用 ACT04 flash 入口不适用 W3。

31 项离线测试通过，0 项失败。模拟 Flash 使用发布的 W1 snapshot 生成临时备份，模拟 verified.json、设备和现场数据。以临时 P-256 密钥验证旧许可拒绝。真实镜像双向及跳写、未注册拒绝、合成 W2 连续切换、保护变化后的 NVS、损坏或中断均有覆盖。另用原 W1 Fake 与本地 esptool 4.14.0 压缩写入路径模拟，适配模拟桩的 encrypted_write、timeout 参数。随后只读复用总控 INT01A 的隔离依赖，在 Python 3.10.19、pyserial 3.5、esptool 4.9.0 下再次运行 W1 原版 image() 和全部 31 项测试，全部通过。两套环境运行相同案例，不重复计数。Windows 恢复入口仍只接受 4.9.0。测试曾遇临时路径索引及桩参数错误，已修复后全量重跑。

GCC 12.4，C++17 示例、状态/事件测试和 Task D 2282a88 原始 feeding、dispense 双控制器联调通过。10 g 为合成交易，模拟记录 10000 mg，估计关闭为真，物理位置未验证。无需公共 ABI 补丁。D01 flap::IO 另有闭门与电源物理证据要求，未把该接口接到硬件。

review.py 复用原 R1 pcb.validate，按启动和签名识别许可状态。历史包为 EXPIRED，许可 NOT_ISSUED，未签发和人工审核提示同源。新请求还需确认属于当前启动，工具不提供签发入口。静态记录支持 null。观察和电气完整性分开，不会自动放行下一次动作。[电气评估](ELECTRICAL_REVIEW.md) 保留运动 HOLD。

## 复现

在 Task A 工作树用原 IDF Python，选择全新输出目录。W1 原始 ZIP 已核对，保持只读。

    mkdir -p logs/act06-repro
    unzip -q ../act06-input/PetFeeder-W1-rev400.zip -d logs/act06-repro/w1
    (cd logs/act06-repro/w1 && sha256sum -c SHA256SUMS)
    python -B tools/act06/package.py ../.. logs/act06-repro/release
    python -B tools/act06/test_restore.py logs/act06-repro/release/windows logs/act06-repro/w1
    python -B tools/act06/interface_package.py ../../handoff/20261230/D/D02_20261230_010218/wt logs/act06-repro/release

使用原 W1 版本复核时，单进程设置 PYTHONPATH 指向总控工作树的 firmware/petfeeder/build/w1-deps，并用 -B 禁止缓存写入。实际结果在 logs/act06-prep/tests-4.9.txt、4.9-env.txt、tests.txt、layout.txt、archive-check.txt、interface/RESULTS.txt、expired.json。现场待确认原板、成功 W1 目录、W2 变动、源镜像、当前 NVS 与审计、复位后新启动及目标运行状态。禁止把模拟结果当作现场凭据。

## W3 时间预算（分钟，未实测）

资料核验 3–5，当前镜像和布局确认 3–6，必要时写 ACT04 及回读另加 4–8，启动预检 2–3，人工审核 3–5，若批准单次动作含现场准备 2–4，归档 2–3，备用回切及核对另加 7–14。假设环境已就绪、USB 传输正常，无中断和人工等待。无需换版约 15–26，需要换版 19–34，含备用回切 26–48。当前未获运动许可，跳过动作减 2–4 分钟。传输明显偏慢时按现场吞吐重新排期，不用时间预算中断写入。
