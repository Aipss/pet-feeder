# PetFeeder C04 Windows 联调

建议解压到新的 C:\PetFeeder\C04，保留 C03-W 原目录、配置和截图。PowerShell 执行以下命令，第一行结果与交接 SHA256 比对。

```powershell
Get-FileHash .\PetFeeder-C04-Windows.zip -Algorithm SHA256
Expand-Archive .\PetFeeder-C04-Windows.zip -DestinationPath C:\PetFeeder\C04
cd C:\PetFeeder\C04
py -3 --version
```

使用 Python 3.10+ 标准库。微信开发者工具登录后导入 miniprogram，touristappid 为占位，按帐号条件选择测试号或本人 AppID。仅限开发工具本机回环调试时关闭合法域名校验。修改 miniprogram/services/config.js 的 profile 后重新编译，禁止自动切换数据源。实际来源以首页 source 标识为准。

|profile|端口|启动方式|
|---|---|---|
|D01_HOST（默认）|8766|按 D01_WINDOWS_TUNNEL.md 先启动 Linux 模拟器，再建立 SSH 转发|
|LOCAL_MOCK|8765|本机运行 py -3 -m backend.server --mode MOCK，或将模式改为 REPLAY 回放 S14R，追加 --d01-weights 则只回放双秤|
|ONENET_LIVE|8767|本机执行 py -3 -B -m backend.check --prompt --serve，或按下文转发 Linux 的同名服务，两者选一|

Linux 运行 LIVE 时，Windows 执行 `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8767:127.0.0.1:8767 wrk`，保持窗口。用 `Invoke-RestMethod http://127.0.0.1:8767/api/status` 核对 source、reported_at 和 field_stale。LIVE 成功只表示读到云端数据，仍需验证时间前进。授权失败只显示错误。所有请求和定时操作都只在本机模拟。停止服务和隧道各按 Ctrl+C。LIVE 检查入口使用内存数据库，进程退出后临时记录不保留。

ZIP 不含 Linux 模拟器、微信登录信息或任何运行凭证。手机回环地址无法访问电脑，未部署公网。C04 的 LIVE 时间明细和 VIS02 标签需在 Windows 再次渲染验证。
