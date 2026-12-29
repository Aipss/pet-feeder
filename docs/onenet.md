# S14 OneNET MQTT 联网与上板交接

`PetFeeder`（产品 ID `di441sJSxa`）已在平台建立，品类为「智慧生活 > 玩具乐器 > AI玩具」，智能化方式为「设备接入」。设备 `PetFeeder-001` 为已启用、尚未激活的直连设备，使用 MQTT、OneJSON、Wi-Fi、自定义方案。实机只有摄像头和 USB。联网测试使用手机热点 `HUAWEI`，已开启 Maximise Compatibility，沿用 S13 Wi-Fi STA。热点名称保持原样，测试不经校园网。

## 设备级凭证

1. 在 OneNET 物联网平台打开现有产品及设备。核对设备接入页的 TLS 主机、8883 端口和 CA 要求。从该设备详情获取设备级密钥，只在本机保存及输入。平台管理凭证留在应用侧。
2. 在产品的物模型页面导入并核对 [物模型文件与完整清单](onenet_model.md)，或手动添加后保存。设备控制台随后用于检查在线状态、属性、事件、服务记录。
3. 执行以下本机命令。在提示处输入设备密钥，脚本使用 OneNET 设备级资源、Base64 解码、HMAC-SHA256 和 URL 编码写入预生成 Token。默认 7 日，到期前重跑并重新构建和更新镜像。也可在私有头文件中填写已有的设备级 Token。 [官方设备鉴权](https://iot.10086.cn/doc/aiot/fuse/detail/624) · [签名方法](https://iot.10086.cn/doc/book/easy-manual/auth.html)

```bash
cd /mnt/data/aipss/PetFeeder
umask 077
python3 tools/onenet/configure_token.py --days 7
cd firmware/petfeeder
cp -n components/network/wifi_credentials.example.hpp \
  components/network/wifi_credentials.private.hpp
chmod 600 components/network/wifi_credentials.private.hpp
```

Wi-Fi 私有文件为 `firmware/petfeeder/components/network/wifi_credentials.private.hpp`，在本机编辑器填写：

```cpp
inline constexpr char wifi_ssid[] = "HUAWEI";
inline constexpr char wifi_password[] = "<仅在本机替换为热点密码>";
```

OneNET 私有文件为 `firmware/petfeeder/components/onenet/onenet_credentials.private.hpp`。本地脚本从示例生成文件；手工配置时保留以下字段：

```cpp
inline constexpr char onenet_product[] = "di441sJSxa";  // 产品 ID / MQTT 用户名
inline constexpr char onenet_device[] = "PetFeeder-001"; // 设备名称 / MQTT 客户端 ID
inline constexpr char onenet_host[] = "mqttstls.heclouds.com";
inline constexpr char onenet_token[] = "<设备级 Token，仅本机填写>";
```

设备鉴权密钥只作为本地签名输入；MQTT 密码字段使用生成后的 Token。Token 脚本只保存 Token，设备密钥不写入固件源文件。私有文件已忽略，Token 与 Wi-Fi 凭证仍会进入编译产物、应用镜像和板端 Flash，构建产物按敏感文件处理。日志只记录阶段和错误类别。

本项目使用 MQTT 3.1.1，Broker 为 `mqttstls.heclouds.com:8883`。客户端 ID 为设备名，用户名为产品 ID，密码为设备级 Token。此连接单独信任编入镜像的项目根目录 `certificate.pem`。该文件由用户从 MQTT 3.1.1 的 MQTTS 证书入口下载，SDK 使用 `OneNET MQTTS` 作为证书验证名称，并检查证书链及有效期。锁定版 ESP-TLS 也将此名称用于 SNI，连接目的地址仍是 Broker 域名。建立连接前须先取得 S13 可信 UTC。 [MQTT TLS 官方接入](https://iot.10086.cn/doc/aiot/fuse/detail/919) · [官方证书包](https://open.iot.10086.cn/doc/mqtt/images/MQTTS/MQTTS-certificate.zip)

## 安全联网测试镜像

继续在正式固件目录执行。使用新的构建目录生成配置，避免继承全开的旧 sdkconfig。以下配置开启摄像头、视觉、Wi-Fi、SNTP、MQTT 和原生 USB Serial/JTAG 文本日志。HX711、SHT40、OLED、舵机、出粮、喂食控制、自动与远程喂食均关闭。

```bash
source /home/aipss/esp/esp-idf/export.sh
idf.py -B build/onenet-board -D SDKCONFIG=build/onenet-board/sdkconfig \
  -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.network;sdkconfig.network_monitor;sdkconfig.onenet' build size

# 后续实测。先核对 USB 节点并设置 PETFEEDER_PORT。
test -n "${PETFEEDER_PORT:-}" &&
  idf.py -B build/onenet-board -p "$PETFEEDER_PORT" flash monitor
```

在日志依次确认 `sta` 获取 IP、`utc` 可信、`onenet` 阶段 6 在线。观察 accepted 增长，并在控制台核对属性和有效标志。用当前 UTC 发送合法服务参数，确认 403 / 禁用且无动作。关闭再恢复热点，记录断开及恢复，核对视觉输出仍正常。比较握手前后内部堆空闲、最低值和最大连续块、PSRAM 空闲、视觉及 cloud 栈余量。ESP-MQTT 栈余量需要后续板端任务诊断采集。以多次重连检查是否持续泄漏。

## 运行边界与统计

- SDK 内置 ESP-MQTT `6af4446a48ae7fa54948edc4e62277ed70abb6e1`。一个客户端，应用持有 1、2、4、8、16、30 秒退避，禁用库自动重连。IP、时间或订阅失效会撤销在线；四个订阅均获 SUBACK 后开放命令通道。
- cloud 与 ESP-MQTT 各 6144 B 栈，优先级分别为 2 和 3。MQTT 输入 1024 B、输出 1536 B、Outbox 4096 B；入站最多 4096 B，单槽重组，12 项控制事件队列，4 项上报确认槽。周期快照默认 10 秒、活动 1 秒，重要变化可提前上报；离线每类最多保留最新故障和喂食结果，覆盖计入丢弃。设备断电后事件不补传。
- `system_state::read_cloud()` 按值提供连接和订阅、TLS 证书标志、最近成功上报时间、待确认数及远程结果。统计分别记录尝试、JSON 编码成功、提交、PUBACK、平台 code=200、应用拒绝、8 秒超时、丢弃。重复回复不重复计数；断链时未获应用层确认的在途上报计丢弃。S19 以同一在线测量窗口内去重后的应用层成功数 / 提交数衡量平台上报成功率，并另报提交前丢弃、断链和超时。模拟数据不用于真实 95% 指标。
- S15 可独立使用 `read_network()`、`read_time()` 完成 HTTP JPEG 抓拍上传；MQTT 保留小型状态与事件。S17 读取有效标志和同步提交状态，以终态事件作为业务完成依据。

S14R 用户已确认物模型导入及固定名称版板端联网。根因是服务端自签名证书 CN 为 `OneNET MQTTS`，与接入 DNS 名称不匹配。经指纹核对的官方专用 CA 与固定预期证书名称共同验证 OneNET 专用身份，并保留证书信任、名称和有效期检查。短测应用层确认 12/12。内部 SRAM 低余量和热点恢复状态见 [实测记录](onenet_board_test.md)。整机长期上传指标与全功能资源验收待测。
