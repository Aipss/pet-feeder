# D01 只读与主机模拟适配

## D01_REAL_HISTORY

tests/extract_weights.py 读取 D01 data/real/225210_pairs.csv 1353 对，取第 65–70 对、首个碗无效对及末三对。仅保留数字和状态。--mode REPLAY --d01-weights 以每 5 秒一对循环展示，/api/status 的 data_source=D01_REAL_HISTORY，session_id=D01-225210，frame 在此是配对序号。weights 下保留各通道的 valid、stable、calibrated、revision、sample_ms、fault_count。故障计数不能说明当前故障。双路未同步则面向 UI 的克数为 null。历史启动毫秒不是墙钟，始终 stale，禁止跨镜像组合视觉、环境或云计数。/api/history 的 telemetry 同源。C01 界面仍沿用回放帧和确认计数标签，D01 计数为空。

## D01_HOST_SIMULATION

依据 D01 INTERFACE.md、scripts/bridge.py 的 from_c 和 scripts/sim.py 的 Session.batch，使用独立编译的 src/session.cpp 内存 Mock。输入仅允许本地显式配置的可信目录，切勿从 HTTP 指定目录。该目录含可执行代码，仅用于受信任 Linux 工作站，未打包主机二进制。以下在 tools/iot 运行，D 指向 D01 交付根，H 指向独立空目录。

```sh
mkdir -p "$H/scripts" "$H/build"
cp "$D"/scripts/bridge.py "$D"/scripts/sim.py "$H/scripts/"
c="$D/src/firmware/petfeeder/components"
g++ -std=c++17 -I"$c/system_state" -I"$c/vision_core" -I"$c/board" -I"$c/feeding" "$c/feeding/controller.cpp" "$D/src/session.cpp" -o "$H/build/session"
D01_HOST="$H" timeout 60 python3 -B -m unittest -v
python3 -m backend.server --mode REPLAY --d01-weights --d01-host "$H" --db host.sqlite
```

每个新 ID 在 SQLite 事务内分配递增整数，原 request_id 防重，计划键由计划号与上海日期时刻形成。C 的 MANUAL、SCHEDULE 映射到 REMOTE_MANUAL、SCHEDULE，D01/1 的 request_id 为十进制字符串，计划 occurrence_id 相同。模拟时钟在创建点启动，timestamp=40000 ms，D 会话使用 sim1，case_id 区分独立场景。C 检查 expires_at，D 限制年龄小于 30 秒，5–20 整克，valid=true、units=g。测试显式注入 30000 ms 边界。D 运行在独立子进程，最多 5000 个模拟 tick、4 秒超时。每次使用新场景，跨请求冷却、并发争抢和生产级防重未集成。历史重量不驱动场景。

审计事件的 d01 包含 request、decision、reason、case_id。受理后含 result.status、reason、job、locked、stop_confirmed、weight_confirmed、bowl_gain_g、hopper_loss_g、actions。顶层保留 C01 状态。模拟完成仅以 D 返回 COMPLETED 为准，重量变化是规定输入。模拟成功采用目标等量变化；失败模式只由测试注入。

|场景|D01 实际结果|
|---|---|
|手动 20 g、定时 12 g|COMPLETED / Target|
|重发原 D ID|Duplicate，C 原 ID 返回原审计|
|过期|Expired|
|故障锁 latch|Dispense|
|重量无效 invalid|Weight|
|执行器不可用 missing|Servo|
|不稳定 unstable|FAILED / SettleTimeout|
|无应答 noack|FAILED / ServoFault|

8 个独立事务与重复检查通过，未复跑 D 线全套试验。CONTRACT_FIXTURE 仅指结构测试。VIS01.offline.1 的六个事件均为 SYNTHETIC_FIXTURE，未接入真实历史。进食状态保持 UNKNOWN。Windows 仅支持脱敏历史和默认 C 模拟，未包含 D01 主机环境。
