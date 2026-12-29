# PetFeeder 正式固件

面向 ESP32-S3 N16R8，使用 ESP-IDF v5.5.4。组件版本由 `dependencies.lock` 锁定。本地视觉默认运行，USB 调试、HX711 GPIO、外围 I2C 和舵机默认关闭。舵机配置见[舵机与机械标定](../../docs/servo.md)。外围 I2C 构建与接线见[环境与显示](../../docs/environment_display.md)。接线、启用与校准见[双路 HX711](../../docs/hx711.md)。

## 编译

从正式项目根目录运行。

```bash
source /home/aipss/esp/esp-idf/export.sh
cd firmware/petfeeder

idf.py -B build/off -D SDKCONFIG=build/off/sdkconfig build
idf.py -B build/off size size-components

idf.py -B build/on -D SDKCONFIG=build/on/sdkconfig \
  -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.usb' build
idf.py -B build/on size size-components
```

首次构建读取目标默认文件和依赖锁，需要 ESP-IDF 已有组件缓存或组件仓库。也可在相应构建目录使用 `menuconfig` 的 PetFeeder 菜单修改 `CONFIG_PETFEEDER_USB_DEBUG`。打开变体使用单独的 sdkconfig，避免两个配置互相覆盖。

生成的烧录参数为 `dio / 16MB / 80m`。ESP-IDF v5.5.4 使用 DIO 引导镜像头，QIO 由二级 bootloader 按配置启用。

## 主机端测试

从正式工程目录运行。

```bash
cmake -S tests -B build/host -DCMAKE_BUILD_TYPE=Release
cmake --build build/host
ctest --test-dir build/host --output-on-failure -V
```

CTest 运行原生视觉与称重测试，以及同一批输入的 S04/S05 Python 与 C++ 输出对比。无需串口、OpenCV 或视觉数据集。

## 后续宿主机运行

从项目根目录运行。

按 [S01 恢复说明](../../docs/usb_transport.md)先核对板卡身份、实际端口、独占读写和恢复镜像。以下命令适用于同一块已验证板卡且 bootloader 与分区布局和 S01 一致的情形，烧录只写 factory 应用。

```bash
cd firmware/petfeeder
idf.py -B build/on -p /dev/ttyACM0 app-flash

cd ../..
/home/aipss/miniconda3/envs/petdebug/bin/python -B tools/vision_debugger/viewer.py \
  --headless --port /dev/ttyACM0 --frames 10 --timeout 30 --save-last \
  --output logs/captures/s06_host
```

使用默认变体时将 `build/on` 换为 `build/off`。通过板卡已连接的 UART0 调试端口以 115200 波特率查看视觉和栈余量日志。例如先将 `PETFEEDER_UART0_PORT` 设为确认过的 UART0 设备节点，再从固件目录执行 `idf.py -B build/off -p "$PETFEEDER_UART0_PORT" monitor`。USB 收图期间由 viewer 独占原生 USB 串口。

S06 已完成主机测试和两个变体编译。板端启动、摄像头取帧、动态堆和栈余量、USB 停读及重连留待后续实测。组件及资源见 [架构说明](../../docs/architecture.md)。

S14 的手机热点、设备级 Token、OneJSON 物模型及原生 USB 文本日志安全构建见 [OneNET 接入](../../docs/onenet.md)。

## H01 板级配置
当前硬件构建、候选接线、安全锁和回滚见 [H00/H01 审计](../../docs/carrier_v14_h00_h01.md)。本页历史外设配置片段保留作软件回归参考。
