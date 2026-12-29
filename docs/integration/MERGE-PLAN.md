# 合入顺序与交接

两个远端查询均只返回 pet/main 5b5f471。共同祖先、完整哈希与路径交集见 [Git 证据](evidence/git.txt)。相对 main，A/B/C/D 分别领先 2/2/6/3 次，落后均为 0。按审核的哈希冻结，不跟随并行开发的分支指针。四条线两两无重叠路径，仍需接口审查。本轮仅导入 B 的本地引用作为新分支起点，未合并其他分支。

|线|本地状态与可合范围|需补交|
|---|---|---|
|B|handoff/20261230/B/VIS02-*/wt 的 458fe41 与 VIS03-*/wt 的 081bd3b 是独立克隆，均干净。后者包含前者，已作为基线。不重复套 VIS02-VIS03.patch|B3 到共享快照的有效位、时间、原因与版本合同，确认机制与 D 同步留档，带真值的样本和延时。禁止用规则结论发请求|
|D|task-d-feeding 2282a88 干净。先纳入 docs/feeding 与 tools/feeding，含 d72adfa D01 和 D02，保留 flap.patch 为测试夹具。D02-FW 的 collector.patch 与 W1 分开处理|W1 原件来源提交、当前板镜像及恢复依据、独占窗口与释放确认、双秤版本和稳定端点、@D1/@B3 原始保留方案。提供干运行端口与正式端口差异及终值证据|
|C|task-c/iot 从 ed6466e 经 2d5e5ba 到 fd28056，末次检查干净。可接着纳入 docs/iot、tools/iot。C03-W 已包含，不叠加累计补丁|8767 LIVE 脱敏新鲜时间和有效位、物模型扩展、ID/定时/回执示例、Windows 截图归档。私有凭证由用户本地处理，不交给仓库|
|A|task-a-actuator c43e69e，已提交 tools/act05 与文档可独立评审。另有 docs/project_status.md 修改、docs/act06 和 tools/act06 未跟踪，未拷入。合入时保留双方状态记录|冻结 ACT06-PREP、W3 注册和回退审查、唯一驱动 IO 合同、截止及停止故障证据、供电实证、闭合反馈和运动授权。最新本地记录仍拒绝签发|

主树为 main，已有未跟踪 handoff/20261229、20261230，含补丁、原件与独立仓库，不整体暂存。W1 在正式根 logs/act06-input/PetFeeder-W1-rev400.zip，15 项与 A 树 logs/act06-prep/w1 一致。tools/d02/w1.py 是 Windows 换版工具，field.py 负责采集，与 D 分支 manual_transfer 不同。仅用于原 ACT04 rev400/profile3 到指定 DEMO-01-SENSE 的流程，不能套用 B3/P。A 未提交 W3_COMPATIBILITY.md 仍拒绝未注册 SENSE-IOT。预检格式通过、虚拟恢复通过都不代表实板可换版。

## 最短演示路线

1. 先用 C04 + D01 模拟手动、定时、拒绝和去重，VIS02 合成结果清晰标识。Linux 与 Windows 分别单进程，避免串口争用。真实云属性另用只读 LIVE，历史时间不能证明当前设备在线。
2. D 保留板卡窗口。收齐身份、恢复和独占证据后另行审批。快速分段备选为 C04 已构建的 Deploy D + network + onenet（不含秤），以及 D 的 SENSE 离线称重。两段演示不能签收同镜像。
3. 同镜像优先把 P 的生成条件转为经过审查的专用配置，保持原 H04 与 H01 保护。接入无动作、无正式账本写入的 Controller 评估路径，固定 USB 单所有者，补齐 tank 和 B 字段、准入与恢复登记，再做有界内存和网络恢复试验。一次只验证一个变更，失败停止。
4. FULL 单独立项。待电气、机械、故障停机、定量误差和单次动作权限逐项具备后再评审。不能靠改 Kconfig 或复用台架授权进入。
