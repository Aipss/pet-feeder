# ACT06-PREP ADDENDUM-02 · 事务接口交付

2026-12-30，基线 20acefe。新版 D 线包为 dist/act06-add02/PetFeeder-ACT06-Actuator-Interface.zip，SHA256 为 0a80905f34ad3d603e5f03fb3a63396baffb274c00ab542d2f987e3df61de60b。原 dist/act06-prep 归档及 W3 工具保持原样。OFFLINE_VERIFIED。真实后端 REAL_LOCKED，无许可。

- [事务与 STOP](../../tools/act06/interface/TRANSACTION_SEMANTICS.md)涵盖 boot + ticket 查询、32 条结果、命令级幂等、票据耗尽、STOP 竞态与分立超时。
- [结果映射](../../tools/act06/interface/RESULT_MAPPING.md)解释旧 ABI 和物理证据隔离。
- [复位与账本](../../tools/act06/interface/RESET_RECOVERY.md)说明 D 线 Store 及未完成事务。上层的原始 command 入口无动作 ID，重传需使用固定 ID 的 issue 或 submit。

Task D 基线 2282a88，dispense/controller.hpp:60、system_state/servo_state.hpp:35–37、dispense/controller.cpp:12,419–424 再次核对。GCC 12.4 C++17 编译独立示例、底层测试、事务测试、原 feeding 与 dispense 双控制器。覆盖补充要求的 18 类场景。双向竞争、丢失 ACK、独立 STOP 票据和重建账本均通过。模拟时间 249 ms 等待，250 ms 触发原控制器中止。销毁两侧运行对象，只保留模拟 Store，重建后拒绝重复请求、未核新请求和零克结算。合成审核上界不能用作实测。全程无真实设备、NVS 或 D 线源码修改。

## W1 来源

handoff/20261230/D/W1_TOOLS/ 尚未同步，路径状态 W1_ARTIFACT_PENDING。正式原件另存于项目根 logs/act06-input/PetFeeder-W1-rev400.zip，130466 字节，SHA256 为 73154a96b2c470f4f0828b3b06925c51b5f9a68b27904197bfee1b93fb850ae0。重新校验并安全解压至 A 工作树 logs/act06-add02/w1，与上次解压逐文件相同，包内 14 项校验通过。依据 W1.md、tools/d02/w1.py:86–113,135 及 check_fw.py。原 W1 成功文件 verified.json 晚于 BACKUP.sha256；[完整备份结构](W3_COMPATIBILITY.md)不变。未使用 D02-FW 候选包替代正式工具。esptool 4.9.0 重新运行原 W3 测试 31/31 通过。尚无 Windows 实际成功目录与板上状态，WINDOWS_UNVERIFIED、HARDWARE_UNVERIFIED。W3 仅限获批恢复与预检，运动 HOLD。

实测输出见 logs/act06-add02 下 w1-check.txt、layout.txt、tests-4.9.txt、rerun.txt 和 unpacked/RESULTS.txt。接口包重新解压后，SHA256SUMS 和复测输出逐字节匹配。复现方式见[接口说明](../../tools/act06/interface/ACTUATOR_INTERFACE.md)。在 A 工作树运行 python -B tools/act06/interface_package.py ../../handoff/20261230/D/D02_20261230_010218/wt 新建的空输出目录。
