# 授权恢复 · OneNET 物联网开放平台 DMP

本项目使用 MQTT 直连设备与 OneJSON 物模型。两个授权分别管理。

|用途|资源和权限|本地处理|
|---|---|---|
|ESP32 MQTT|设备级 products/{pid}/devices/{name}，设备接入、发布、订阅权限|原 tools/onenet/configure_token.py 使用设备密钥、2018-10-31 和 HMAC-SHA256。它会写固件私有头，本次不要运行。旧设备授权过期，恢复 HTTP 不会使设备重新上线|
|HTTP 属性读取|产品级 products/{pid}，允许读取目标产品设备属性|[官方安全鉴权](https://open.iot.10086.cn/doc/aiot/fuse/detail/1464) 指定 2022-05-01。用产品 AccessKey 或管理员签好的限时产品授权。产品授权可能包含额外能力，代理只实现固定域名的一条 GET。工具拒绝用户级、项目级或设备级授权|

## 最少操作

1. 在 OneNET 控制台的「产品开发」→「产品列表」选对应产品，在操作列进入「产品开发」→「产品信息页面」，核对产品 ID 和产品 AccessKey。在该产品设备列表确认设备名称。两项标识已有本地配置，唯一缺失的秘密是有效产品授权或其签名输入，二选一。无需截图或把任何凭据发给他人。
2. 在仓库 tools/iot 或 ZIP 解压根打开交互终端。Linux 运行 `python3 -m backend.check --prompt`，Windows 运行 `py -3 -m backend.check --prompt`。三次隐藏输入依次为产品 ID、设备名称、产品级完整 authorization 值（以 version= 开头，不含 Header 名）或产品 AccessKey。输入不能隐藏时停止。使用 Key 时仅在进程内生成一小时的签名。不要在命令行参数或 Shell 历史输入秘密。
3. 该命令只做一次 HTTPS 查询，连接与读取超时各 5 秒。退出码 0 且打印 LIVE OK、最新上报时间及 recognized 非零表示取得可识别属性。stale=True 表示至少一项已过期。查询成功不证明设备在线。CONFIG 缺配置，SCOPE 资源错误，EXPIRED 过期，AUTH 检查签名和系统时间，FORBIDDEN 核对权限，DEVICE 或 PRODUCT 核对标识，NO_SAMPLE 检查是否有支持的属性和毫秒时间。
4. 演示可直接运行 `python3 -m backend.server --mode LIVE --port 8767 --prompt`（Windows 用 py -3），本地 GET /api/status 验证 source=LIVE、reported_at 与 valid。停止后配置丢弃。使用预先注入的服务端进程环境 ONENET_PRODUCT_ID、ONENET_DEVICE_NAME、ONENET_AUTHORIZATION 时省略 --prompt。模板 .env.example 仅列变量名，不自动读取磁盘。禁止放入前端、Git、ZIP、日志或截图。授权到期需重新签发并重启。

[设备属性最新数据查询](https://open.iot.10086.cn/doc/aiot/fuse/detail/1421) · [官方错误码](https://open.iot.10086.cn/doc/aiot/fuse/detail/1469)。平台文档没有说明本次设备的具体授权是否开通，仍需受权用户验证。

## 一次输入并在成功后启动

在 tools/iot 执行 `python3 -B -m backend.check --prompt --serve`。隐藏输入一次，检查时只发一次 GET，打印可识别的属性名、上报时间与 stale，不输出属性值或设备标识。检查失败直接退出。成功则同一进程沿用授权，仅在 127.0.0.1:8767 提供 LIVE，采用内存数据库以免启动已有计划，退出即丢弃临时计划与审计。仅收到状态查询时按短期缓存策略查询，无后台云轮询。Ctrl+C 结束。只做检查可省略 --serve。
