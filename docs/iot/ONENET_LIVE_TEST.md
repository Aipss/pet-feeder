# C02-L 属性读取验证

依据国内 OneNET 官方文档中心物联网开放平台文章 [1421](https://open.iot.10086.cn/doc/aiot/fuse/detail/1421)、[1464](https://open.iot.10086.cn/doc/aiot/fuse/detail/1464)、[1469](https://open.iot.10086.cn/doc/aiot/fuse/detail/1469)。字段表为 data.list，示例为 data 数组，均有离线解析用例。time 为属性上报毫秒时间，无法确定传感器实际采样时刻。忽略 expect_value，不将查询或 MQTT 连通性当作设备在线。

在 tools/iot 运行 python3 -B -m unittest -v tests.test_c02.Live。7 项组合测试含形状、模拟 GET、过期和资源错配、错误映射、并发缓存、部分数据与回放。CONTRACT_FIXTURE 仅根据官方结构构造。测试中无生产密钥。错误覆盖 10001、10403、10408、10410、10421、10500 及 HTTP 403、429、503 和超时。HTTP 429 是通用防御处理，未从平台观察到具体限额。按 5 秒共享缓存合并并发，429 缓存错误 30 秒。失败不复用上一成功值。

REAL_CLOUD BLOCKED。检查环境无授权，backend.check 返回 CONFIG，无带授权请求，不知道当前实际返回结构、最新值和时间。历史短测与模拟 GET 均不计本轮真实查询。授权步骤见 ONENET_AUTH_RECOVERY.md。
