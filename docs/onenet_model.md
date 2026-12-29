# PetFeeder OneNET 物模型与命令协议

产品 `PetFeeder`，ID `di441sJSxa`，直连设备 `PetFeeder-001`。主题前缀为 `$sys/di441sJSxa/PetFeeder-001/thing/`。使用设备侧 MQTT 3.1.1 和 OneJSON 1.0。下表为设备端相对前缀的 Topic。 [OneNET 通信主题](https://iot.10086.cn/doc/aiot/fuse/detail/920) · [属性和事件](https://iot.10086.cn/doc/aiot/fuse/detail/902) · [设备服务](https://iot.10086.cn/doc/iot_platform/book/device-connect%26manager/thing-model/protocol/OneJSON/service.html)

| 方向 | Topic 后缀 |
|---|---|
| 发布 | `property/post`、`event/post` |
| 订阅 | `property/post/reply`、`event/post/reply` |
| 订阅 | `service/feed_once/invoke`、`service/cancel_feed/invoke` |
| 发布 | `service/feed_once/invoke_reply`、`service/cancel_feed/invoke_reply` |

## 属性

全部自定义、只读。每个属性包装为 `{"value":…}`。例如 `{"id":"19","version":"1.0","params":{"bowl_weight_valid":{"value":false}}}`。无效数值省略，应用必须同时读取有效位，以免把平台保留的历史值当成当前值。RSSI 无效时省略。重量可为负值。

| 标识符 | 类型与取值 |
|---|---|
| `vision_valid`、`pet_present` | bool。视觉无效时省略 `pet_present` |
| `bowl_weight_valid`、`hopper_weight_valid` | bool |
| `bowl_weight_g`、`hopper_weight_g` | double，−100000～100000 g，步长 0.001 |
| `environment_valid` | bool |
| `temperature_c` | double，−45～130 °C，步长 0.01 |
| `humidity_rh` | double，0～100%，步长 0.01 |
| `auto_feeding_enabled`、`feeding_active` | bool |
| `feeding_state` | int32，0 禁用、1 空闲、2 预留、3 出粮、4 结算、5 冷却、6 恢复 |
| `daily_feeding_count` | int32，0～1000000 次 |
| `daily_feeding_g` | double，0～35184372088.832 g，步长 0.001 |
| `cooldown_remaining_s` | int32，0～4294968 秒，向上取整 |
| `fault_active` | bool |
| `fault_reason` | int32，0～399。0 无故障，100 加舵机故障、200 加出粮原因、300 加喂食阻止原因 |
| `time_valid` | bool |
| `wifi_rssi` | int32，−128～127 dBm |

## 事件

`device_fault` 为故障事件，输出 `reason` int32（1～399）。示例 `{"id":"20","version":"1.0","params":{"device_fault":{"value":{"reason":103}}}}`。

`feeding_result` 为信息事件，字段均由设备输出。

| 标识符 | 类型与取值 |
|---|---|
| `request_id` | string，最多 20 个字符。远程事件使用云端业务请求 ID，本地事件使用 S12 请求 ID |
| `dispense_id` | string，最多 10 个字符，0 表示无关联出粮事务 |
| `elapsed_ms` | int64，0～4294967295 ms。远程从提交到结果，本地取关联出粮耗时 |
| `target_g` | double，0～50 g，步长 0.001。无有效目标时为 0 |
| `source` | int32，0 视觉、1 本地手动、2 远程手动、3 定时 |
| `result` | int32，0～15，见状态码 |
| `reason` | int32，0～1100。S11 结果原因，或 1000 加 S12 审核阻止原因 |
| `measurement_valid` | bool |
| `bowl_delta_g`、`hopper_delta_g` | double，−200000～200000 g，步长 0.001，仅有效测量才发送 |
| `error_g` | double，−200050～200050 g，步长 0.001，仅有效测量才发送 |

## 服务及安全约束

| 服务标识符 | 输入 | 同步输出 |
|---|---|---|
| `feed_once` | `request_id` string，1～13 位正十进制；`target_g` double，5～50 g，最多 3 位小数；`created_utc` int64，1704067200～4102444799，Unix 秒 | `status` int32，0～15 |
| `cancel_feed` | `request_id` string，新的操作 ID；`target_id` string，被取消的远程喂食 ID，小于本操作 ID；`created_utc` 同上 | 同上 |

示例请求 `{"id":"123","version":"1.0","params":{"request_id":"1001","target_g":20,"created_utc":1764730800}}`。测试时用当前 UTC 秒替换示例时间。安全固件返回 `{"id":"123","code":403,"msg":"rejected","data":{"status":2}}`。如果功能开启，`200` / `status:9` 表示进入 S12 队列，最终结果由事件给出。远程业务 ID 与平台消息信封的 `id` 独立。应用共享一个设备级、持久、严格递增的 feed/cancel ID 分配器，超时后查询结果，重试只复用原请求。板端在提交 S12 前写入 40 B NVS 记录，保存完整最近命令与高水位。低于高水位一律视为已消费，最近或活动记录仍可区分同 ID 参数冲突。重启不恢复执行，保留高水位。同一设备更换 Flash 或清除 NVS 属于重新配备设备，需要先处理旧命令。

状态码为 0 无、1 格式非法、2 禁用或未在线、3 时间不可信或不在窗口、4 重复、5 冲突、6 忙、7 存储失败、8 拒绝、9 已排队、10 审核通过、11 出粮开始、12 成功、13 失败、14 取消、15 结果未知。服务回复分别使用 400、403、408、409、503、200 等；实际结果通过 `feeding_result`。超过 30 秒或超过当前 UTC 未来 2 秒的命令均拒绝。保留 MQTT 消息丢弃，DUP 仅是传输标记，所有消息都按业务 ID 校验。S12 的额度、冷却、传感器和机械安全检查适用于全部远程请求。

## 控制台设置

[上传用 OneNET 物模型](onenet_thing_model.json) 以项目根目录的[控制台下载模板](../thingmodel-json-import.json)为格式依据。文件顶层为 `properties`、`events`、`services`。属性使用 `accessMode: "r"`。事件使用 `eventType` 和 `outputData`。服务使用 `callType: "sync"`、`input` 和 `output`。导入模板没有 `functionMode`。两个同步服务均只回复提交或拒绝状态，最终出粮结果仍由 `feeding_result` 事件异步上报。

在产品的物模型编辑页面重新上传，预览并核对 19 个属性、2 个事件和 2 个服务后保存。用户此前上传时，控制台拒绝了 `callType: "s"`。修订文件已按本地模板核对。用户在 S14R 确认物模型已成功导入并配置完成。 [官方导入导出操作](https://iot.10086.cn/doc/iot_platform/book/device-connect%26manager/thing-model/thing-modle-manager.html)

在项目根目录运行 `python3 -B tools/onenet/test_thing_model.py -v`，检查模板字段、必填参数、类型、数值范围及功能点标识符。
