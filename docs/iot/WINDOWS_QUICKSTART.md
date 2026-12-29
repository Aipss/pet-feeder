# Windows 快速联调

1. 从可信渠道获取候选 ZIP，校验 SHA256 后解压。

```powershell
Get-FileHash .\PetFeeder-C01-Windows.zip -Algorithm SHA256
Expand-Archive .\PetFeeder-C01-Windows.zip -DestinationPath C:\PetFeeder\C01
cd C:\PetFeeder\C01
py -3 --version
py -3 -m backend.server --mode REPLAY
```

2. 使用 Python 3.10 或更高版本，含 sqlite3，无需 pip。没有 py 启动器则使用 python。保持窗口运行。第二个窗口执行以下命令，健康检查仅确认代理运行。回放应显示 REPLAY、历史启动时间和过期提示，重量未知。

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
Invoke-RestMethod http://127.0.0.1:8765/api/status
```

3. Ctrl+C 后执行 `py -3 -m backend.server --mode MOCK` 展示模拟重量及温湿度。故障演示加 --fault。模式切换保留本地计划和审计。
4. 可选 LIVE 仅由有权限的用户在代理进程环境提供 ONENET_PRODUCT_ID、ONENET_DEVICE_NAME 和 ONENET_AUTHORIZATION（已授权查询最新属性的完整 authorization 值）。从控制台读取标识。不要使用旧 MQTT Token。不要在命令历史或截图中留下凭据。可用以下 PowerShell 交互输入，结束后关闭终端。

```powershell
$env:ONENET_PRODUCT_ID = Read-Host 'Product'
$env:ONENET_DEVICE_NAME = Read-Host 'Device'
$s = Read-Host 'Read-only authorization' -AsSecureString
$env:ONENET_AUTHORIZATION = [Net.NetworkCredential]::new('', $s).Password
py -3 -m backend.server --mode LIVE
```

5. 微信开发者工具由用户登录，导入 C:\PetFeeder\C01\miniprogram，选择小程序。touristappid 仅占位，按工具可用入口选择游客、测试号或替换为自己的 AppID。仅在本地开发模拟器开启“不校验合法域名、web-view、TLS 版本以及 HTTPS 证书”，确认详情中生效。services/api.js 的 base 和 interval 为地址及轮询毫秒数。端口修改须与 --port 一致。手机上的 127.0.0.1 指手机自身，真机需另备符合微信要求的 HTTPS 合法域名与受控访问，不将本地无鉴权代理暴露到公网。未发布。
6. 首页验证手动刷新、切页停止轮询、断开代理错误显示。喂食页先取消再确认 20 g，核对唯一 ID 与“模拟受理”。计划页分别选择 08:00 和 19:00 示例保存，默认禁用。另建未来两分钟内计划，启用并关闭小程序，保持代理运行。到时重新打开检查上次触发与记录页，再重启代理确认同分钟无重复，编辑、停用并删除测试计划。检查 Windows 时钟同步。真实出粮与实机控制均不可用。
