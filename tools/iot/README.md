# PetFeeder C04 · 课程演示

从仓库 tools/iot 或解压目录运行 Python 3.10+，仅标准库。Windows 详见仓库 docs/iot/WINDOWS_QUICKSTART.md（发布包内同名文件）。Linux 运行以下命令之一，Ctrl+C 退出。必须指定模式，默认仅监听 127.0.0.1。

```sh
python3 -m backend.server --mode REPLAY
python3 -m backend.server --mode MOCK --port 8765 --host 127.0.0.1
python3 -B -m backend.check --prompt --serve
```

环境变量名见 .env.example，程序不自动加载文件。LIVE 只读，授权缺失返回 502。REPLAY 每 5 秒切换同一次实测的下一条视觉样本，按启动毫秒关联不晚于该帧的最近云计数，循环播放。MOCK 每次请求生成当前模拟样本，设备在线状态始终未知。直接使用 backend.server 默认使用工作目录 demo.sqlite，check --serve 使用内存库，可用 --db 隔离。禁止将数据库或授权放入导出包。--fault 可演示拒绝模拟请求，--window 1 至 60 配置计划过期秒数。任何模式均无真实控制出口。单实例使用，代理无用户鉴权，请保持回环监听。

复验在包根下运行，Node 18+ 仅用于 UI 测试。

```sh
python -m unittest -v
node tests/ui.js
python tests/metrics.py
python -m tests.minute
```

最后一项最多等待 70 秒，使用内存数据库。Python 用例仅绑定本机随机端口，不访问云端。指标脚本默认读取包内脱敏夹具，重写两个指标文件。字段与接口见 docs/iot。无构建步骤，无需 npm。

新增 --mode LIVE --port 8767 --prompt 与 python3 -m backend.check --prompt 的终端隐藏授权。详见 ONENET_AUTH_RECOVERY.md。--mode REPLAY --d01-weights 只播放独立历史重量片段。Linux --d01-host 的可选主机对接参见 D01_INTEGRATION.md，未设置 D01_HOST 时自动跳过两项外部主机集成测试。

C04 默认保留 C03-W 的 D01_HOST（8766），单机模拟请切换 LOCAL_MOCK（8765），真实只读查询选 ONENET_LIVE（8767）。在 miniprogram/services/config.js 修改 profile 后重新编译。运行 node tests/live_ui.js 检查 LIVE 显示逻辑。可选 VIS02_EVENTS 指向 B 线原 vision_behavior_events.jsonl；无文件时该测试跳过。回放命令为 python3 -m backend.server --mode REPLAY --vis02-events <离线文件路径>，使用 LOCAL_MOCK 地址，来源标为 VIS02 合成场景，不启动已有数据库中的计划。
