# ACT05-R1 原板与电池 B · Windows

只使用 PCB_B_TPS5430。当前尚无真实运动许可。保持电池 B 拔离。新包解压到独立目录，不覆盖旧包、日志或 %LOCALAPPDATA% 下的 ACT04 标记。保留同一 Windows 账户。使用 ESP-IDF PowerShell，Python 3.10+、pySerial 3、cryptography，烧录才需要 esptool 4/5。

## 先执行这一条预检

    cd D:\Aipss\current\SmartPetHealthFeed\visual\PetFeeder-ACT05-R1-PCB-B
    python -B .\bench.py preflight

关闭占用 COM17 的程序，确认 B 已拔离再输入 B-OUT。只查询 B status，不会发送 permit、arm、GO、PWM、供电或烧录命令。若要完全离线检查文件和环境，使用 python -B .\bench.py verify。

回传屏幕最后打印的 review-request.zip 即可。它只包含指定的状态字段、版本、应用摘要和阻塞码。不含授权文件、密钥、串口身份、路径、原始日志或个人备注。若未生成包，回传终端文字。HOLD 退出码为 2。MISSING_PERMIT 同时显示 ELECTRICAL_REVIEW_REQUIRED 属正常待审。复位、故障、已使用、回执缺失、旧固件和配置不符均停止，保留文件，不清标记或反复重刷。

## 固件与审核

ACT04、ACT05 和 R1 的 app 完全相同。rev=400、profile=3、原安装回执一致时沿用。status 不能直接读取板上完整应用摘要。若提示不符，先让总控核对，勿自行刷写。仅在确认原 ACT03-B1 需要升级且另获授权后，B 与舵机均拔离，执行 python -B .\bench.py flash，再预检。只写应用，禁止全擦除。status 命令保留。

现场人员须在全断电时核对 U4 插头极性与绝缘，确认空载、可立即手拔 B。若接线需要断开主控电源，在最终预检前完成，B 仍拔离。不要为取证单独通电。原始现场记录交由审核人判断，普通表不能证明瞬时最高电压。7.99 V 未排除，供电与 U3 状态未验证，不能凭风险接受、表显零或签名当作电气通过。

仅当证据充分且明确获准，审核人在工作站为该启动签发 permit.json。放到 bench.py 旁，切勿编辑、上传或复用旧许可。保持同一启动，重新 preflight。READY 仅代表软件检查允许进入人工流程。复位后失效。

## 仅在获得真实许可且现场安排后

    python -B .\bench.py neutral

确认 B-OUT UNLOADED。只有预检、许可和板端校验通过且明确提示接 B 时，才由现场人员接入 B。使用预先安全固定的直流电压表测 U4.2 对 U4.1。不能可靠固定或不能随时断 B 则停止。默认零且 LED3 暗才确认 ZERO LED-DARK。14 秒内人工输入本次 GO 与数字。首次 1500 µs 也可能旋转。50 Hz 五个脉冲，100 ms PWM，185 ms 软件兜底。

意外运动、持续不停止、异常电压、灯常亮、发热、重启、失联或状态不明，立即拔 B，不等软件。当前终端 Ctrl+C 尝试 STOP。仅在串口空闲时可另行 python -B .\bench.py stop。正常停转、灯灭、表值下降时可被动观察至约 5 秒提示后拔 B。GPIO1 低与信号停止均不能证明实际断电。

拔 B 后按提示记录 1 未动、2 顺时针、3 逆时针、4 抖动、5 持续异常、6 复位、7 供电异常、8 其他。方向以面对输出轴为准。真实运动时长不明留空。普通表读数记入备注，独立峰值记录问题直接回车，保留 UNKNOWN。断联或复位未进入记录时可执行 python -B .\bench.py observe 补记。保留 logs 目录。首次结束即停，review 和 jog 不在本次流程内，缺少独立电压证据仍不得再次授权。
