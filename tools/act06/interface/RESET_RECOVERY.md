# 复位与 D 线账本

reset(new_boot,now) 仅模拟。若动作未结束，记录 INTERRUPTED、Cause::Reset 和 STOP_UNKNOWN，撤销旧模拟许可，清空本次票据空间。旧 boot 查询返回 STALE_SESSION。reset_record() 是主机进程中保留的模拟诊断副本，物理运动、停转和断电未知。禁止自动继续动作或重复投喂。未完成或仍需复核时 recovery_required 保持锁定。

A 线适配器不写 NVS，不负责跨进程持久化。断电后无法靠 RAM 还原动作事实。D 线 feeding::Controller 和其 Store 负责持久化事务，不能仅靠 last_ticket 记账。

1. D 线在调用 dispense.submit 前先保存 pending_id、dispense_id、reserved_mg、pending 标志及 recent。若需恢复票据级诊断，上层另行在已有审计链中保留 boot、业务号、命令号、票据及事件序号。当前 Ledger 本身没有这些全部字段。
2. 重启后先加载并验证账本，核对 pending、fault、uncertain 和 dispense.recovery_required。未完成时进入 Recovery。旧动作和重复业务号均不得自动再次提交。若账本缺失、损坏或状态不一致，保持锁定交人工处理。
3. 先核对原记录和实际设备状态。不可将断联、停止未知或缺少称重证据解释为零克。复用原 recover(inputs,audited_upper_mg)；pending 时审核上界不得低于保留量，还须满足原时间、闸门及终态等条件。A 线只报告状态，不代替 D 线执行审核或写账。
4. test_controllers.cpp 以真实 D 控制器启动一次模拟任务，销毁 A/D 运行对象，只保留测试 Store，再构造全新控制器。验证 pending 重建、拒绝重复 ID 和新请求、拒绝零克及模拟审核上界记账。示例的 10000/11000 mg 均为测试夹具，不是现场结论。

本次未修改 D 线源码、公共 ABI、设备或 NVS。没有真实许可，仍须物理状态、审核与真实联锁全部允许后才可能部署真实后端。
