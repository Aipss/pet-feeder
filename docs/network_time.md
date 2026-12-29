# S13 Wi-Fi 与可信 UTC

目前 GOOUUU ESP32-S3-CAM 只连接摄像头和 USB。实机验证只使用视觉、Wi-Fi 和时间服务配置。HX711、SHT40、OLED、舵机、定量出粮及喂食控制均关闭。

## 私有凭证与安全构建

在正式固件目录执行以下命令，用本机编辑器填写实际 SSID 和 WPA2/WPA3 Personal 密码。空配置会显示 `Unconfigured`，不启动 Wi-Fi 驱动。密码支持 8～63 个可打印 ASCII 字符，或 64 个十六进制字符。

```bash
cd /mnt/data/aipss/PetFeeder/firmware/petfeeder
umask 077
cp -n components/network/wifi_credentials.example.hpp \
  components/network/wifi_credentials.private.hpp
chmod 600 components/network/wifi_credentials.private.hpp
```

私有头文件和构建目录已列入忽略规则。凭证会明文进入本地镜像、编译产物及板端应用 Flash。Wi-Fi 使用 RAM 存储，不把凭证写入 NVS。请保护私有文件和镜像。程序日志不打印密码。

```bash
source /home/aipss/esp/esp-idf/export.sh
idf.py -B build/network-board -D SDKCONFIG=build/network-board/sdkconfig \
  -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.network;sdkconfig.network_monitor' build size
```

`sdkconfig.network_monitor` 只为原生 USB Serial/JTAG 加上文本日志镜像，USB 图像流保持关闭。UART0 仍为主控制台。已有 UART0 连接时可省略 monitor 片段。烧录前核对目标板身份、设备节点、串口独占和恢复方案。全开软件验证构建包含候选外围驱动，当前板子不使用它。

```bash
# 将 PETFEEDER_PORT 设为已确认的板卡 USB 设备节点。
test -n "${PETFEEDER_PORT:-}" &&
  idf.py -B build/network-board -p "$PETFEEDER_PORT" flash monitor
```

观察 `sta` 日志的阶段、IPv4、重试、断线原因及堆统计，观察 `utc` 日志的同步年龄、状态和 UTC Unix 秒。分别短暂断网与重新连接，检查回退和恢复。上板还需记录内部堆空闲、最低值、最大连续块、PSRAM 使用量、视觉任务栈余量及重连期间的变化。复用视觉已有的 `stack_min` 日志，并对比同一构建联网前后的堆数据。

## 网络状态

独立 STA 任务优先级 3、栈 4096 B。Wi-Fi/IP 回调只入有界事件队列，驱动调用与重连定时由任务负责。关联和 DHCP 各预留 15 秒，失败后依次等待 1、2、4、8、16、30 秒，后续封顶 30 秒。连续 3 次认证或安全握手类失败进入故障。主动 `network::stop()` 停止重连并释放 STA，一次启动对应一次 STA 运行。初始化复用 NVS，保留现有账本和校准数据。

`system_state::read_network()` 返回线程安全副本，包含阶段、IPv4（网络字节序）、RSSI 及有效位、断线原因、重连次数和最近状态变化时间。关联成功先进入 `Associated`，有效 IPv4 才进入 `Online`。本阶段不探测公网。S14 和 S15 可在 `ip_valid` 时尝试各自连接，并独立处理服务端可达性及连接错误。

## 时间与 S12 接口

IP 有效时启动 ESP-IDF `esp_netif_sntp`，丢失或变化时停止或重建同步会话。主服务器可通过 `CONFIG_PETFEEDER_NTP_SERVER` 设置，默认 `pool.ntp.org`。`sdkconfig.network` 提供两个服务器槽，`CONFIG_PETFEEDER_NTP_FALLBACK` 可填备用服务器。使用 lwIP 原生一小时同步周期。时间任务优先级 2、栈 4096 B。

`system_state::read_time()` 返回线程安全 UTC 快照，包含有效位、最近成功同步的单调时间、年龄、阶段和异常。读取会重新检查当前时钟及年龄，不依赖日志更新周期。第一次有效同步前以及重启后，时间不可用。接受范围为 2024～2099 年。已建立的 UTC 由单调时间推进，短时失去网络时可继续使用，默认年龄达到 24 小时即失效。该阈值为工程初值，实际时钟漂移待测。

UTC 相对预计进度向前或向后偏差超过 5 秒即撤销信任。错误的重复同步不能把基准移到跳变后的日期。后续同步须回到原单调预测的容差内才恢复。容差内的小调整维持 UTC 单调递增，跨 UTC 午夜的小调整也不会提前释放下一日额度。首次同步只有有效事件和年份范围可供本机关联，普通 SNTP 的可信标志属于应用层判断，时间源未经密码学认证。

开启时间服务时，通过 `feeding::install_clock(time_service::trusted_utc)` 供 S12 读取。S12 继续执行其账本 UTC 日、持久化高水位和冷却校验。未知、过期或异常时间不产生新的正常喂食请求，时间服务不使能舵机或更改额度。S16 的本地时区和定时解释保留到后续阶段，UTC 账本自然日继续沿用。

本次主机侧使用确定性事件和模拟时间。实际 Wi-Fi、DHCP、SNTP、断线恢复和动态内存都待上板。
