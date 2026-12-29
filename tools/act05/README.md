# ACT05 · COM17 · 外置受控 5 V 首次单次运动

当前只允许离线检查。W1 以后由总控安排。电池 B 始终拔离，U4 三针全部空置。现场没有合格外置组件、接线未经核实或无本次签发许可时止于 W1。请勿使用 USB、开发板 5 V 或普通常通电源替代。保留所有旧日志、标记和 %LOCALAPPDATA%\PetFeeder\ACT04。

## W0 文件和环境

在 Windows 的 ESP-IDF PowerShell，将压缩包内容解压到独立可写目录。使用 Python 3.10+、pySerial 3、esptool 4/5。核对外部 SHA256 后执行

    cd D:\Aipss\current\SmartPetHealthFeed\visual\ACT05
    python -B bench.py verify

## W1 无动力预检

断开外部 5 V、B 和舵机，关闭其他 COM17 程序。仅原板由 ACT03-B1 升级时执行一次 flash。按屏幕确认，保存原分区、原 app 和输出日志。只写 app。已由 ACT04 原客户端安装且留有回执时跳过 flash。失败不要重刷或清标记。

    python -B bench.py flash
    python -B bench.py status

status 应为 rev=400、profile=3、cfg=1，reset 为 1 或 11，phase、release、used、fault、hard、en、out、pad 和控制错误均为零。rail=UNKNOWN。异常暂停。若外置线束已齐备，先由现场人员在全部断电时装妥，再恢复主控 USB，保持外部动力断开后做 status。签发用最后一次启动的 logs 子目录 rx.log。任何复位后旧许可失效。

## W2 外置供电审核

只接受外置独立 5 V 受保护电源和受控线束。GPIO1 控制默认断开的高侧开关，GPIO2 经独立电平转换，外部开关后端同时供舵机和转换器输出侧。共地，禁止接 U4 或向板内注入 5 V。现场专业人员确认无反灌、启动电流裕量、输出保护、默认断电、开关切断、信号和可立即拔离的外部动力插头。以器件保证和实际装配验收记录供人工核查。普通表不能证明瞬态。将审核人签发的 permit.json 放到 bench.py 旁，无需编辑。许可仅限该启动。禁止上传。

## W3 仅一次

    python -B bench.py neutral

按提示确认 B 和外部动力都断开、空载。仅看到 Connect approved external source now 才由现场人员接通已审核的外部输入。确认开关后的舵机接头对地为零且 LED3 暗，键入 ZERO LED-DARK。LED3 仅指示旧电源。按提示在 14 秒内输入 GO 和当次数字。1500 µs 可能转动。目标 50 Hz、五脉冲、100 ms PWM，185 ms 为软件兜底。观察是否转动及自停。

异常、复位、无法确认停转或供电未撤销，立即拔外部动力插头，不等提示。当前终端 Ctrl+C 可尝试 STOP。仅在 COM 空闲时可用 python -B bench.py stop。PWM 停止、GPIO1 低和实际动力断开分别判断。正常停止且读数下降时可观察至约 5 秒提示，随后断开外部动力。

## W4 断开动力后记录

自动保存 rx.log、io.jsonl、summary.json、capture.csv 和 observed.json（视完成程度）。面对输出轴选择 1 未转动、2 顺时针、3 逆时针、4 抖动、5 持续异常、6 控制器复位、7 供电异常、8 其他。记录正常拔离或紧急切断、自停、实际观察时长和备注。无独立电压记录直接回车，不能填估计值。若复位或断联导致未进入记录界面，拔离外部动力后用 python -B bench.py observe 给最近尝试追加一次观察。不会改变判定。

本轮到此结束。离线重算可用 python -B bench.py report 日志路径。review 与 jog 是保留的后续命令，不在首次流程内。缺少实际电压记录时 review 仍会拒绝再次授权。
