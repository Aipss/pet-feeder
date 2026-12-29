# S14R OneNET 首次板端联网短测

用户已确认 OneNET 物模型导入完成，设备级 Token 与 HUAWEI 手机热点凭证已填写。ESP32-S3-CAM 仅连接 OV3660 和 USB。测试使用 `build/s14r-board`，开启视觉、Wi-Fi STA、SNTP、OneNET MQTT/TLS 和原生 USB 文本日志。HX711、外围 I2C、SHT40、OLED、舵机、定量出粮、Feeding Controller、自动及远程喂食和 USB JPEG 传输均关闭。

## 本次验收记录

**S14R PASS。** 证据来自用户宿主机实测摘要，ESP-IDF v5.5.4，ELF SHA256 前缀 `b1d9cc34d`。8 MB PSRAM、OV3660、Wi-Fi、DHCP 和 SNTP 正常。固定证书名称版通过 TLS 与 MQTT 鉴权，OneNET 达到 `phase=6 error=0`，即四项订阅确认后在线。视觉持续至第 280 帧，约 2.174 FPS。短测未出现异常重启或内存分配失败。

应用层计数为 `attempted=12 submitted=12 accepted=12 rejected=0 timeout=0 pending=0`。12/12（100%）仅对应本次短测样本。热点自动重连由后续 H02 C 镜像补证，用户确认 MQTT 自动恢复。恢复时刻和恢复后的确认计数未提供。见 [H02 C 日志摘要](ssd1309_h02.md)。

### 实测动态内存与风险

| 指标 | 用户实测 |
|---|---:|
| TLS 前内部 RAM 空闲 | 74,883 B |
| 联网稳定后内部 RAM 空闲 | 47,107 B |
| 内部 RAM 历史最低 | 3,859 B |
| 内部 RAM 最大连续块 | 9,728 B |
| PSRAM 空闲 | 6,579,512 B |
| 视觉任务栈最低余量 | 2,948 B |
| Cloud 应用任务栈最低余量 | 1,372 B |

内部 SRAM 历史最低余量和最大连续块均偏低，TLS 前后内部空闲差为 27,776 B。该差值反映两个采样时刻间的系统变化。S15 需测量 MQTT 与 HTTPS 共存时的动态内存和连续块，评估可迁移缓冲的 PSRAM 分配及 TLS 握手错峰调度。当前测量只覆盖联网安全版。

### TLS 修订

ESP-IDF v5.5.4 已重建 `build/s14r-board/petfeeder.bin`，镜像 3,580,592 B，静态 DIRAM 183,979 B，factory 剩余 4,611,408 B（约 56%）。核对嵌入 PEM 与源文件一致，安全开关保持预期，`native_onenet` 通过。构建日志为 `build/s14r-board/tls-fix.private.log`。

- 实际证书文件为根目录 `certificate.pem`。PEM，Subject 与 Issuer 均为 `C=CN, O=CMIOT, CN=OneNET MQTTS`。Basic Constraints 为 `CA:TRUE`，OpenSSL 自签名校验通过。有效期为 2019-05-29 01:09:28 至 2049-05-21 01:09:28 UTC。SHA-256 指纹为 `7D:E9:BC:4C:1A:ED:01:34:46:67:64:56:78:D4:49:74:12:10:B1:70:49:48:98:38:BF:63:79:53:B3:E9:01:17`。
- OneNET TLS 改用此 CA。此前失败最终定位为服务端自签名证书 CN 为 `OneNET MQTTS`，无 SAN，与接入 DNS 域名不匹配。当前执行环境的 Broker DNS 解析失败，官方 ZIP 也无法在本环境重新下载比对。
- 在 `MQTT_EVENT_ERROR` 内复制 SDK 提供的错误类型、ESP-TLS 错误、Mbed TLS 错误、验证标志及 socket errno。日志打印可获取的证书验证原因及握手前后的堆指标。SDK 仅在能提取对端证书时保存详细标志，因此 0 不能排除验证失败。
- 原日志中内部堆最低 5,399 B。TLS 内部内存分配及缓冲配置保留，先验证证书修订后的实际堆与连接表现。

可先在宿主机项目根目录验证在线证书链，无需发送 MQTT 凭证。

```bash
openssl s_client -connect mqttstls.heclouds.com:8883 \
  -servername mqttstls.heclouds.com -showcerts \
  -CAfile certificate.pem -no-CApath -no-CAstore \
  -verify_hostname mqttstls.heclouds.com -verify_return_error </dev/null
```

## 宿主机执行

在宿主机从交互终端执行。私有头文件已填写，构建目录和日志按敏感资料保存。在执行烧录前核对 USB 插拔前后的节点、目标板身份及串口独占，确认旧镜像可恢复。示例端口须按实际枚举结果填写。

```bash
(
set -eo pipefail
cd /mnt/data/aipss/PetFeeder/firmware/petfeeder
umask 077
source /home/aipss/esp/esp-idf/export.sh
mkdir -p build/s14r-board
idf.py -B build/s14r-board -D SDKCONFIG=build/s14r-board/sdkconfig \
  -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.network;sdkconfig.network_monitor;sdkconfig.onenet' \
  reconfigure
cmake --build build/s14r-board --parallel 12
idf.py -B build/s14r-board size

if grep -Eq '^CONFIG_PETFEEDER_(HX711|PERIPHERAL_I2C|SHT40|OLED|SERVO|DISPENSE|FEEDING|ONENET_REMOTE|USB_DEBUG)=y$' build/s14r-board/sdkconfig; then
  echo '安全配置检查失败，已停止烧录。'
  exit 1
fi
find /dev -maxdepth 3 \( -name 'ttyACM*' -o -name 'ttyUSB*' -o -path '/dev/serial/by-id/*' \) -ls
# 仅在已确认该节点属于目标板后填写，例如 /dev/ttyACM0。
printf '已核对的 USB 串口: '
read -r PETFEEDER_PORT
if [ -c "$PETFEEDER_PORT" ] && [ -r "$PETFEEDER_PORT" ] && [ -w "$PETFEEDER_PORT" ]; then
  idf.py -B build/s14r-board -p "$PETFEEDER_PORT" flash &&
  idf.py -B build/s14r-board -p "$PETFEEDER_PORT" monitor 2>&1 | tee build/s14r-board/s14r-monitor.log
else
  echo '串口不存在或读写权限不足。'
  exit 1
fi
)
```

以上命令按 Bash 语法编写。记录约 3～5 分钟，按 `Ctrl+]` 退出 monitor。

## 判读与断线恢复

1. 冷启动记录 PSRAM、OV3660 初始化及持续递增的视觉 `frame`、`valid`、`stack_min`。核对 CatDetect 和 DogDetect 的初始化与推理日志。
2. 按顺序核对 `sta` 关联及获得 IPv4、`utc` 进入可信状态、`onenet` 阶段 4（连接中）、5（已连接并等待订阅确认）、6（四项订阅确认后在线）。TLS 或鉴权失败时记录 error 和 tls_flags，按 Wi-Fi、DHCP、DNS、SNTP、TLS、MQTT 鉴权、订阅顺序定位。
3. 在 phase 6 后确认属性 `attempted`、`submitted` 与 `accepted` 增加。只有 `accepted` 增量代表匹配到 OneNET 应用层 code=200。同时记录 `rejected` 和 `timeout`。
4. 保留握手前后以及恢复后的 `internal free`、`min`、`largest`、`PSRAM free`、视觉 `stack_min` 与 `cloud_stack_min`。cloud 栈属于应用任务，当前日志无法直接取得 ESP-MQTT 内部任务的栈余量。核对分配失败、异常重启及视觉是否持续。
5. 首次获得应用层确认后关闭热点约 15 秒，再恢复一次。记录 Wi-Fi 断开、MQTT 撤销在线、重新获得 IPv4、MQTT 重新订阅和 `accepted` 继续增加，以及重连前后的内存数据。
6. OneNET 控制台查看 PetFeeder-001 在线状态及最新属性记录。核对 `vision_valid` 和 `pet_present`，以及 `bowl_weight_valid`、`hopper_weight_valid`、`environment_valid` 为 false。可选调用 `feed_once`，只核对 403 禁用响应。

### 专用证书名称与 SNI 复测

用户已在宿主机确认 DNS 可解析，OpenSSL 使用 DNS 名称校验时返回 62（hostname mismatch）。服务端报告的 CN 为 `OneNET MQTTS`，没有 SAN。用户随后用 DNS SNI 获得与本地 `certificate.pem` 一致的服务端 SHA-256 指纹，并使用 `OneNET MQTTS` 验证名取得 TLS 1.2 验证成功。固件已设置 `broker.verification.common_name = "OneNET MQTTS"`，保留专用 CA 和名称检查。

锁定版 ESP-MQTT 将 `common_name` 传给 ESP-TLS。Mbed TLS 用同一个 `mbedtls_ssl_set_hostname()` 参数做证书名称验证和 ClientHello SNI。内置 MQTT/TLS 配置没有分别设置两者的字段。本次用户的 OpenSSL 结果使用 DNS SNI，用户随后确认固定名称版板端 TLS 已成功。两者均连接原 Broker，证书身份统一用 OneNET 专用名称验证。

在宿主机、项目根目录运行。该命令可对比两种 SNI 的握手和公开证书指纹，并打印 `MATCH`。

```bash
(
set -euo pipefail
expected=$(openssl x509 -in certificate.pem -noout -fingerprint -sha256)
for sni in mqttstls.heclouds.com 'OneNET MQTTS'; do
  printf 'SNI: %s\n' "$sni"
  handshake=$(timeout 15s openssl s_client \
    -connect mqttstls.heclouds.com:8883 -servername "$sni" \
    -CAfile certificate.pem -no-CApath -no-CAstore \
    -verify_hostname 'OneNET MQTTS' -verify_return_error -showcerts -tls1_2 </dev/null)
  actual=$(openssl x509 -noout -fingerprint -sha256 <<<"$handshake")
  printf '%s\n' "$actual"
  if [ "$actual" != "$expected" ]; then
    echo 'FINGERPRINT MISMATCH'
    exit 1
  fi
  echo 'MATCH'
done
)
```

双 SNI 命令保留作证书身份复核。实际固定名称版的 TLS、MQTT 鉴权、订阅和应用层确认已通过用户实机短测。
