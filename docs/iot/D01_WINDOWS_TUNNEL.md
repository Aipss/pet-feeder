# Windows 微信开发者工具经 SSH 连接 Linux D01

链路为微信开发者工具 → Windows 127.0.0.1:8766 → SSH 本地转发 → Linux 127.0.0.1:8766 → Python REPLAY → D01 内存模拟。仅限本机开发者工具，手机上的回环地址属于手机自身。无需云端授权。历史重量与模拟出粮状态相互独立。

## Linux 启动

在项目根运行本轮交付目录中的 start_d01_host.sh。它定位 C02-L 的 host 和现有 worktree，设置独立数据库，并调用 tools/iot/start_d01_host.sh。换目录部署时也可直接在 tools/iot 设置绝对路径 D01_HOST（含 scripts/bridge.py、scripts/sim.py、build/session 的可信 Linux 模拟目录）与 D01_DB（独立测试库），再执行 ./start_d01_host.sh。

实际 CLI 如下，脚本固定回环地址及端口，仅额外允许 --fault 测试代理故障拒绝。请勿同时运行两个实例。

```sh
python3 -B -m backend.server --mode REPLAY --d01-weights --d01-host "$D01_HOST" --db "$D01_DB" --host 127.0.0.1 --port 8766
curl -fsS --max-time 5 http://127.0.0.1:8766/health
```

## Windows PowerShell

电脑需已配置 wrk 作为 Linux 工作站的 SSH 别名。启动后保持窗口打开。

```powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8766:127.0.0.1:8766 wrk
```

另开 PowerShell 窗口，核对 health 的 ok、d01_host、simulation_only 为 true，status 的 data_source 为 D01_REAL_HISTORY，capabilities.max_target_g 为 20。

```powershell
$base = 'http://127.0.0.1:8766'
Invoke-RestMethod "$base/health" -TimeoutSec 6
Invoke-RestMethod "$base/api/status" -TimeoutSec 6
$headers = @{'X-Pet'='1'}
$body = @{mode='SIMULATED';request_id=[guid]::NewGuid().ToString();target_g=20;expires_at=[DateTime]::UtcNow.AddSeconds(60).ToString('yyyy-MM-ddTHH:mm:ss.fffZ')} | ConvertTo-Json
$r = Invoke-RestMethod "$base/api/feed" -Method Post -Headers $headers -ContentType 'application/json' -Body $body -TimeoutSec 8
Invoke-RestMethod "$base/api/requests/$($r.request_id)" | ConvertTo-Json -Depth 8
```

C02-W 的 miniprogram/services/api.js 将 base 设置为 http://127.0.0.1:8766，保存并重新编译。仅开发环境开启本机网络调试选项。手动 20 g 与未来一两分钟的 12 g 计划应返回模拟受理，/api/events 可查计划请求。测试后删除计划。前端应按 capabilities 做整数限制，blocked_reason 非空时提示修正旧计划。编辑重量时应清空旧请求及回执。D01 重量模式应显示配对序号，隐藏空的上传确认计数。Windows 修改请保留在自身工作副本中。

顶层 status=ACCEPTED_SIMULATED 表示模拟受理。d01.decision 与 d01.reason 是仲裁结果。d01.result.status、reason、job、locked、stop_confirmed、weight_confirmed、bowl_gain_g、hopper_loss_g、actions 是模拟终态及证据。拒绝时可能没有 result，代理本地拒绝时没有 d01。重复 HTTP ID 返回首条审计，d01.repeat 是工作器内部的 D01 防重检查。COMPLETED 仅为模拟结果，失败示例有 SettleTimeout、ServoFault。每个新 ID 是独立场景。

## 停止和排查

- 在 SSH 与 Linux 服务各自窗口按 Ctrl+C。仅关闭隧道不会停止 Linux 调度器。
- 本地端口被占用时用 Get-NetTCPConnection -LocalPort 8766 检查，关闭自己启动的重复隧道或改 SSH 的第一个端口并同步修改前端。Linux 端保持 8766。
- SSH 失败先用 ssh -G wrk 核对本机别名。不要关闭主机身份校验。隧道成功但访问失败时检查 Linux 本机 /health、模拟目录、数据库写权限。连接到旧代理时检查 d01_host 和端口。过期错误先核对两机时间。
- Windows 备用方案为在更新后的 tools/iot 目录执行 py -3 -m backend.server --mode MOCK --host 127.0.0.1 --port 8765 --db backup.sqlite，前端切回 8765。无需 SSH，没有 D01 主机回执。旧 C02-W 后端仍可能接受超限值，请使用 C03-L 后端并保留 Windows UI。
