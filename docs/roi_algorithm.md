# S04 单帧 ROI 判断

## 配置

沿用 [roi_example.json](../tools/vision_debugger/roi_example.json)。QVGA 320×240 主视图的 ROI 为下方三分之一，半开矩形 `[0,160,320,240]`，归一化 `[0,2/3,1,1]`。修改时同步更新图像尺寸与归一化值，已有仅包含 ROI 的配置可继续使用。

| 配置字段 | 默认 | 含义 |
|---|---:|---|
| confidence_threshold | 0.6 | 猫狗置信度下限 |
| roi_overlap_threshold | 0.2 | 裁切后的框内像素落入 ROI 的比例下限 |
| min_bbox_area_ratio | 0.0 | 裁切后的框面积占整幅图面积的下限，默认关闭面积过滤 |

## 接口及坐标

```python
from roi import evaluate_frame
result = evaluate_frame(detections, image_width=320, image_height=240, config=roi_config)
```

核心仅依赖 Python 标准库。输入直接使用 S01 的 `detections`，每项含 `class`、`score` 和整数像素 `box`。ESP-DL 3.3.15 的检测 NMS 以 `x2-x1+1` 和 `y2-y1+1` 计算面积，输出坐标限幅至最后一个像素。算法拒绝原始端点相等或反向的退化框，再将有效框的右下端点加 1，裁切到 `[0,width) × [0,height)`。重叠比例为交集面积除以裁切后的框面积。边界相接时交集为零，即便阈值设为零也要求实际交集。置信度、面积比例和重叠阈值均接受等于下限的结果。

- `valid` 表示帧尺寸、配置和检测容器有效。合法空列表是有效帧。非空容器中若没有任何坐标和置信度合法的猫狗项，帧为无效。混合帧逐项拒绝坏数据。
- `pet_detected` 表示至少一个合法猫狗框通过置信度下限。`pet_in_roi_raw` 表示至少一个目标还通过面积和重叠过滤。无效帧两项均为 false。猫狗双模型重复识别同一个目标时按存在布尔值处理。
- `detections` 提供逐项的 `clipped_bbox`、`bbox_area_ratio`、`bbox_roi_overlap`、`roi_qualified` 和拒绝原因。帧级错误在 `error`，使用的阈值在 `thresholds`。
- S05 接收已解码帧的 `valid`、`pet_detected` 和 `pet_in_roi_raw`，同时要求上游 `boot_id`、`frame` 及单调接收时间。有效空帧可作为阴性输入，无效帧应保留其无效状态。见 [S05 接口](vision_state_algorithm.md)。

## 离线复验

从项目根目录运行。通过 `--roi` 可指定已有的兼容配置。快照 JSON 保留原始检测元数据，并在 `roi_evaluation` 下单独记录判断。标注图显示重叠比例，Headless 预览底栏显示单帧结果。

```bash
P=/home/aipss/miniconda3/envs/petdebug/bin/python
timeout 35 "$P" -B -m unittest discover -s tools/vision_debugger -v
"$P" -B tools/vision_debugger/viewer.py --headless --replay logs/captures/s01_usb \
  --synthetic-boxes --frames 1 --sample-every 1 --output logs/captures/s04/example
```

离线样本与合成框用于检验软件。实景标定、更多真实正样本、场景准确率和物理 USB 拔插留待最终整机测试。 [测试日志](../logs/s04_tests.log) · [冒烟日志](../logs/s04_smoke.log)
