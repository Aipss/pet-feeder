# D01/1 模拟合同
tests/sim.py 的 Session.batch 接收 LOCAL_MANUAL、REMOTE_MANUAL、SCHEDULE、VISION_AUTO，顺序同上，忙时不排队。request_id 为非零十进制 63 位字符串，timestamp 为本会话单调毫秒，30 秒内有效。session_id 必须匹配，valid=true，units=g，target_g=5–20。计划 occurrence_id 绑定持久分配的请求号。视觉测试另需有效离场和进入条件，ROI 不能代表进食。tests/bridge.py 做离线映射。
received 表示收到，ACCEPTED 只受理。status() 返回快照，forward_executed 指模拟前进指令。仅停止和终值都确认才完成，未知、故障禁止自动补粮。进程内 seen 不跨进程，控制器重建用同一内存账本保留最近 16 个预留号，长期防重依赖上游持久化和稳定映射。
