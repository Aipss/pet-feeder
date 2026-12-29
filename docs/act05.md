# ACT05-R1 · 原板电池 B 单次空载台架

**READY_FOR_WINDOWS_PRECHECK**。限无动力预检，真实运动 HOLD。取代 58bbbe7 中的供电方案。旧记录和旧包保持原样，不要混用。当前没有实机许可。[Windows 手册](../tools/act05/README.md)

## 许可链及原报错

ACT05 的 bench.py 由 tools/act05/package.py 对 ACT04 包内客户端应用 client.patch 生成，无单独的 tools/act05/bench.py。旧 neutral 在打开 COM 前检查包、脉宽、许可文件是否存在。第 385 行因文件缺失抛出异常，尚未执行预检、接 B 提示或 GO。旧客户端与工作站工具还要求 EXT5_SWITCHED 及其证据前缀，直接放入旧 ACT04 文件也不兼容。R1 改用 PCB_B_TPS5430 并保留原有台架保护。

1. preflight 自动验包、检查 Python 环境与许可，仅在交互 Windows 下确认 B-OUT 后核对 COM17 USB 身份，发送一次 B status。无 D permit、ARM、GO、STOP 或烧录命令。复用原账户 ACT04 的安装回执和每次占用记录。rev=400/profile=3 加回执是兼容依据，协议没有返回全量 Flash 摘要。原 ACT03-B1 固件无法直接运动。回执缺失时先对照原部署日志，不靠重刷清锁。
2. 自动导出 review-request.zip，只有 request.json，字段白名单排除串口身份、路径、令牌、原始日志与许可。该请求是人工审核输入，无硬件远程证明能力。收到新鲜原板状态和真实现场依据后，审核人需独立核实，未满足条件不签。当前拒绝把表显、风险接受或模拟数据当成电气验收。
3. 在 Task A 工作树用 IDF Python 运行 tools/act05/reviewer.py，三个位置参数依次为请求 ZIP、人工审核原件、包含原 ACT04 build 的项目根。仅在证据充分且总控明确批准时才可执行。程序核对未使用、锁定且无故障的本次启动、原 app 与匹配 ELF、签名公钥，人工确认后才在请求旁独占创建 permit.json。工作站必须持有原 ACT04 私钥，Windows 只需包内公钥。签名记录绑定请求、审核原件摘要及 PCB_B_TPS5430 域。人工原件内容不由程序自动判真。未签发实机许可。
4. Windows 验证 app、配置、证据摘要和 ECDSA P-256 签名。固件使用编入的公钥、ACT04 前缀、当前 boot、小端序、ELF SHA256 和 32 字节证据摘要独立验签。固件不解析供电配置，也无法识别真实接线。preflight 的 READY 仅说明客户端条件满足。neutral 再查状态，板端接受签名后仍需现场零态确认、限时挑战及单次 GO。断电复位不恢复动作，跨启动许可无效。
5. 首次 50 Hz、1500 µs 候选、5 个脉冲、100 ms PWM、185 ms 软件兜底。PAD-R1、MCPWM、心跳、断联、STOP、故障锁存、崩溃记录、NVS 与标定不变。保留原始结果与观察，缺少独立电压记录时仍不得复核重动。禁止自动重试。

## 原板现场判据

| 证据层次 | 结论 |
|---|---|
| 已确认 | Final_1 网表与[原理图索引](h05b1-r3-power.md)吻合。B 经保护至 VBAT_B，GPIO1 经 Q4/Q5 控制 ENA_B，U7 可禁止，U15 TPS5430 经 L4 至 5V_SERVO，U3.6 与 U4.2 共网。U4.1 接地，GPIO2 经 R12、U3.3 至 U3.4、U4.3。ACT02C 数字五脉冲 1500.225 µs、周期 20 ms。ACT03 主要表显 5.12 V，短暂 7.99 V，最终零。首读异常已留痕，PANIC 记录早于接 B。没有实物动作记录。 |
| 现有条件可确认 | B 拔离，检查明显损坏、U4 极性、默认关断状态、故障和复位记录、表夹绝缘及现场可拔 B。无需再做 GPIO 或静态隔离实验。若以后获准，在同一次窗口前查默认零及 LED3 暗，结束看停转和下降，记录实际显示和拔离时机。无安全测点时不带电移动表笔。 |
| 现有证据不足 | 无法确认实际启停峰值在 U3 推荐供电上限 5.5 V 内、建压在 60 ms 内稳定、带舵机启动不跌破 4.8 V、U3 未损及实际 U4.3 正常。普通表不能证明这些短时事件，板端 rail 保留 UNKNOWN。若历史 7.99 V 为真则超过 [TI U3](https://www.ti.com/lit/ds/symlink/sn74lvc1t45.pdf) 6.5 V 绝对上限。目前无足够依据判定特定器件损坏或指定维修，不能批准实际运动。 |
| 立即停止 | 默认非零、意外灯亮、可见电压越界或回升、持续运动、异常发热、接触不可靠、复位、通信异常、关断或停转不明，立即拔 B，不等软件，保留记录。 |

## 离线复现

在 logs/act05-worktree 内加载 IDF Python，运行 python -B tools/act05/package.py ../..。只读原根 ACT04 基础包及公开头文件，输出在本工作树 dist/windows_flash。包内无私钥和许可。测试使用临时无关密钥及模拟数据。原 host-act04/peer 分别以 stop、disconnect、timeout 跑有界回归。见本工作树 logs/act05-r1/。Windows 和实物尚未验证。
