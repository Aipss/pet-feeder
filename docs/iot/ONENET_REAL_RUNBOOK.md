# OneNET 真实验收最短路径

## 1. 授权用户先验证 HTTP，不需要开发板

在 Linux 的 tools/iot 或 Windows 解压根，选择一个交互终端执行。只查一次时省略 --serve。

```sh
python3 -B -m backend.check --prompt --serve
```

Windows 用 `py -3 -B -m backend.check --prompt --serve`。按提示隐藏输入产品 ID、设备名称和有效产品级完整 authorization 或产品 AccessKey。控制台「产品开发」→「产品列表」→对应产品「产品信息」及设备列表。签名版本 2022-05-01、范围 products/{pid}。Key 仅用于进程内生成一小时授权。产品权限可能较广，这个程序仅向固定主机发送最新属性 GET，不写设备。不要发送或截图输入内容。

检查成功标志为 LIVE OK、recognized 大于零及可识别属性的时间和 stale。过期历史值也可能返回成功。配置不全、过期、权限不足或无可识别样本会退出。成功后 --serve 复用授权，仅监听 127.0.0.1:8767，使用内存库。仅在状态请求时按缓存查询。终止用 Ctrl+C。

Linux 运行时，Windows PowerShell 保持以下隧道。若代理直接运行在 Windows，跳过 SSH。

```powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8767:127.0.0.1:8767 wrk
```

另开窗口运行 `Invoke-RestMethod http://127.0.0.1:8767/api/status`。检查 source=LIVE、reported_at、field_stale、reported_flags 和 valid。当前缺产品授权，真实回包待验。

## 2. 00 总控另行安排设备授权及镜像

原设备签名已于 2026-12-27 16:06:52 上海时间过期。HTTP 授权不会恢复 MQTT。以下操作仅供总控批准后的独立私有固件构建环境使用，C04 未运行设备凭证写入命令。软件 ZIP 不含固件工具。

在私有项目根，确认目标产品与设备匹配、私有头已忽略、构建目录与其他人隔离。授权用户从设备详情取设备密钥，在本地交互式终端运行：

```sh
python3 -B tools/onenet/configure_token.py --days 7
```

该工具校验身份、隐藏输入设备密钥，以 2018-10-31、设备资源 products/{pid}/devices/{name} 和 HMAC-SHA256 生成签名，更新 firmware/petfeeder/components/onenet/onenet_credentials.private.hpp。默认 7 天，接受 1–90 天。只输出到期时间。原密钥不保存。设备签名编入应用，必须重新构建并在另行授权下部署新应用，旧板不会自行生效。

另由用户在本地按 docs/network_time.md 从 wifi_credentials.example.hpp 准备同目录 wifi_credentials.private.hpp（firmware/petfeeder/components/network 下），未发现当前主树中的私有 Wi-Fi 头。确认有效热点和 SNTP 可达。必须从可信私有基线提供根 certificate.pem，本地 Git 工作树不含此 CA。严禁关闭证书校验。所有私有头、产物、构建缓存均不得入库或导出。

建议首轮用 Deploy D 加 sdkconfig.network 与 sdkconfig.onenet。完整片段为 sdkconfig.defaults、sdkconfig.deploy、sdkconfig.network_monitor、sdkconfig.ssd1309、sdkconfig.environment_uart、sdkconfig.network、sdkconfig.onenet。保持 UART_PROBE、HX_RAW、HX_CAL、ONENET_REMOTE、FEEDING、DISPENSE、SERVO 和所有台架功能关闭。该轮不覆盖双秤，同步上云须另行解决 board.hpp 的显式互斥。不要直接复用空凭证编译样本。

## 3. 验收记录

1. D 线释放设备后，00 总控确认板卡身份、当前镜像可恢复、独占窗口、物理隔离与部署授权。不要在有人占用串口时并行连接。设备启动后观察 Wi-Fi、IP、UTC 可信、TLS、订阅及 phase=6 error=0。以上仅证明接入。
2. 在同一启动会话设有界观察窗，建议 3 分钟，记录首尾 attempted、submitted、accepted、rejected、timeout、pending，最后留足 8 秒处理待定。accepted 必须增加。以唯一逻辑尝试为分母、匹配属性回复 code=200 为成功，PUBACK 不计。若仅有累计计数，注明按计数差估算。记录首次、末次属性上报时间及内存、栈余量，避免把连接成功当上传率。
3. Windows 将 miniprogram/services/config.js 的 profile 改成 ONENET_LIVE 并重新编译。看首页 LIVE、有效性和各项上海上报时间，跨两个实际上报周期与 HTTP 数据核对，至少一项有效且时间前进。30 秒以上过期提示、无效项留空、未知在线状态均保留。离线或授权失效应清空旧展示，不回退。截图隐藏身份与凭证。页面模拟请求不证明真实出粮。
