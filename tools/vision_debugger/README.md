# Linux 视觉调试工具

在工作区根目录运行。沿用 S01 调试固件和现有 `petdebug` 环境。固定依赖见 [requirements.txt](requirements.txt)，协议和固件恢复见 [USB 传输说明](../../docs/usb_transport.md)。

## Headless 采集与验收

S02R 确认 Headless 为必验方式，实时窗口、鼠标、快捷键和图形桌面均为可选项。沿用 S01 固件。确认 Espressif USB 串口、读写权限及无其他读者后，在宿主机普通终端运行。

```bash
P=/home/aipss/miniconda3/envs/petdebug/bin/python
"$P" -B tools/vision_debugger/viewer.py --headless --port /dev/ttyACM0 \
  --frames 100 --timeout 120 --sample-every 10 --save-positive \
  --max-samples 10 --max-empty 5 --max-positive 5 --output logs/captures/s02r/host
"$P" -B tools/vision_debugger/viewer.py --headless --replay logs/captures/s01_usb \
  --sample-every 1 --max-samples 3 --output logs/captures/s02r/history
```

每次创建独立的私有 session 目录，其中每个样本子目录有原始 `frame.jpg`、`frame_annotated.png` 及同帧 `frame.json`。预览叠加 ROI 边框与半透明区域。根目录的 `summary.json` 包含有效包、损坏包、接收 FPS、退出原因及保存数量。有样本时生成 `contact_sheet.jpg`，最多 12 张、960×1280。串口来源区分 USB 和 PTY，回放与合成框在样本元数据和图中标明。回放不产生实时接收时间。真实猫狗样本可在采集时将镜头分别对准猫图和狗图，保存匹配帧。置信度及框为模型输出。

默认采用 `roi_example.json` 的暂定下三分之一，`--roi` 可指定自有配置。 `--sample-every N` 按有效包顺序采样，`--save-positive` 额外采样有框帧，两者命中同帧只保存一次。总上限及可选分类上限取共同约束，达到上限后继续接收。 `--save-last` 在上限允许且末帧尚未保存时追加末帧。Ctrl+C 退出码为 130，输出摘要并释放串口。正检测采样仅用于调试。

## 可选实时画面

在 Linux 图形桌面的终端确认 Espressif USB by-id 指向正确设备，运行 `fuser -v /dev/ttyACM0` 检查占用，退出 monitor、probe 或其他串口读者后启动。viewer 和 probe 均使用 pyserial 独占锁，其他读者也应主动退出。

```bash
umask 077
P=/home/aipss/miniconda3/envs/petdebug/bin/python
"$P" -B tools/vision_debugger/viewer.py --port /dev/ttyACM0 --scale 2
```

默认图像区为 640×480，状态栏在下方。猫框为绿色，狗框为蓝色，旁边显示端侧模型置信度。ESP-DL ESPDet 按预处理逆缩放映射到原图，再对原图边界限幅。查看器按闭区间像素坐标在原图叠加检测框，然后等比缩放。双模型推理均在 ESP32 执行。

状态栏显示设备帧号、启动标识、猫狗数量、两次推理耗时和发送前堆快照。USB Rx FPS 根据当前连接及启动内最近 30 个有效接收时间计算。GUI submit FPS 是最近 30 次提交给 OpenCV 的频率，桌面合成器的实际刷新率未测量。S01 未传 Pipeline 耗时与设备持续推理频率，所以这两项显示 `--`。USB 统计包括有效包、损坏包、同次启动内序号缺口、乱序或重复、启动变化及串口错误。时间戳是 Linux 校验通过时间。断开串口，或最后一帧超过默认 2 秒未更新时，保留最后画面并显示 `STALE`。串口失败后每秒尝试重新打开，画面与退出操作仍可用。

## ROI 与快照

- 左键从图像区开始拖动。鼠标坐标按比例映射到原图像素。两个端点像素都包含在所选范围内，横向或纵向没有拖动距离的选区会被拒绝。
- `R` 保存 ROI，默认 `captures/roi.json`。首次显示时按原图尺寸回读。尺寸不符或坐标无效时跳过配置。可用 `--roi` 指定文件。
- `C` 清除当前画面的 ROI。已保存的配置可在下次启动重新加载。
- `S` 保存当前帧。每组三个文件在 `captures/<时间戳>_<启动标识>_<帧号>_<UUID>/` 下，支持 `--output` 更换目录。成功保存后终端打印路径。
- `Q`、Esc、关闭窗口或 Ctrl+C 退出。

ROI 采用原图半开边界 `[x1,y1,x2,y2]`，要求 `0 <= x1 < x2 <= width`、`0 <= y1 < y2 <= height`。归一化依次除以 `width,height,width,height`。末端可以等于图像宽高。框选结果仅供配置，实物 ROI 留待 S04 标定。

`frame.jpg` 是未重新编码的 JPEG。`frame_annotated.png` 是含已完成 ROI 和检测框的预览图。`frame.json` 保留同一帧元数据、ROI、来源、时间、过期标志和 `detections_reviewed: false`，省略 Base64。设备预测和合成框都需要人工审核才能用于训练标注。

## 回放与有界测试

```bash
"$P" -B tools/vision_debugger/viewer.py --replay logs/captures/s01_usb
"$P" -B tools/vision_debugger/viewer.py --replay logs/captures/s01_usb --synthetic-boxes
"$P" -B tools/vision_debugger/viewer.py --headless --replay logs/captures/s01_usb --save-last
"$P" -B tools/vision_debugger/viewer.py --port /dev/ttyACM0 --headless --frames 30 --timeout 45 --save-last
"$P" -B tools/vision_debugger/test_viewer.py
```

回放按文件名顺序读取同名 JPEG/JSON，每 0.5 秒推进一帧。窗口会在末帧停留供检查，无界面回放在播放完成后退出。带模拟框的回放、预览和快照 JSON 均带对应来源标识。实时 GUI 短测可添加 `--frames 30 --timeout 45`。正检测实机验证可将镜头对准准备好的猫图和狗图，分别观察端侧的类别、置信度及框位置，并用 `S` 保存证据。

`protocol.py` 供 viewer 和 serial_probe 共用，保留 S01 的 384 KiB 行上限、严格 Base64/JPEG/坐标校验以及按 LF 恢复的机制。viewer 复用同一次 JPEG 解码得到的像素，probe 继续使用原有 CLI 和统计格式。

## S03 基准测试与暂定 ROI

`benchmark.py` 提供无界面长期收包、异常统计和机器可读报告。正常长测和停读恢复分开运行。命令和报告判读见 [S03 性能测试文档](../../docs/vision_benchmark.md)。可用 `"$P" -B tools/vision_debugger/test_benchmark.py` 在 Linux 上复现历史样本伪串口测试。

暂定 ROI 为猫头高度主视图下方三分之一，半开区间 `[0,160,320,240]`。若要在 viewer 查看并编辑示例，先复制为独立的本地配置。

```bash
mkdir -p captures
cp -n tools/vision_debugger/roi_example.json captures/roi_provisional.json
"$P" -B tools/vision_debugger/viewer.py --port /dev/ttyACM0 \
  --roi captures/roi_provisional.json
```

实景标定留待 S04。
