# INT01-B Windows 现场候选

Windows 10/11，Python 3.10+。先在独立、限本人访问的非同步目录用 Get-FileHash 比对总控提供的 ZIP SHA256，再解压并运行 verify.bat。离线验证仅需标准库，不接触 COM。PUBLIC 永久禁止安装。PRIVATE 的 BIN、ZIP、板卡绑定和本地备份均敏感。不要转发、上传或放入 Git。

现场 Python 需 pyserial 3.5、esptool 4.14.0。仅经总控确认 W1 完成、D 释放 COM17、板卡独占、B 与 MG996R 均断开、允许复位和 app-only 更新后进行。每次操作使用新的私有解压目录。未获授权停在离线校验。

1. 取得 W1 原始 verified.json，放在此目录。由总控根据 D 的实装回执单独填写 approved.json。w1_receipt_sha256 是该文件字节摘要，w1_installed_sha256 是 W1 实际应用摘要，boot_sha256 是已安装启动程序前 22272 B 的摘要。w1_factory_sha256 有回传时填写安装 SENSE 后 8192000 B 的摘要，否则保留 null，由现场完整备份记录。target_sha256 必须等于总控独立确认的 PRIVATE APP 摘要。所有摘要为小写十六进制。不要填 ZIP 摘要。运行 py -3 -B switch.py preflight。
2. 授权后运行 py -3 -B switch.py install --exclusive。按提示核对身份及写入对象。保存 before-install 下的全量备份，写入仅限 0x10000 的完整 APP，保持 DIO 80 MHz 16 MB。校验回读、分区、启动区和 NVS，工具不会自动重启。失败停止，保留现场，禁止盲重试。
3. 仅在获准启动后手动启动，运行 py -3 -B switch.py startup --exclusive，120 秒内记录脱敏 startup.jsonl 和 ACT06-R1-installed.json。核对 Rev7/12、启动标识、复位原因、故障、在线及平台 ACK。FULL 还需看到推理和有效 @V4。回执的版本来自回读 APP 描述符。未见 ACK 时继续标记云端未通过。只向 A 提交脱敏回执。
4. 单独采集用 py -3 -B logs.py --capture 120 > run.jsonl 或离线 py -3 -B logs.py --file rx.bin > run.jsonl。重定向使用 cmd.exe，不与 D02 或其他采集器同时打开 COM17。查看 type 为 @V4 的 captured_ms、inference_completed_ms、behavior_completed_ms、behavior_valid 和 sequence_delta，按 boot_id、seq、frame_id 对应。@D1 是当前状态，@S1 是诊断，MSG 的 SUBMIT、REPLY 分开。
5. 经单独授权回退时保留原有目录及备份，运行 py -3 -B switch.py rollback --exclusive。仅允许本包已知 PRIVATE APP 回到原 W1 SENSE。工具保留 before-rollback 并验证回读，不恢复 ACT04、NVS 或启动程序。回退到较短应用后尾部可能留有旧数据，板卡继续按敏感资产管理。切换另一包须先获准回到 W1 并重核该次 W1 应用与分区摘要。未知或部分写入状态必须停机交总控恢复。

W2-A 和 W2-B 分开保存，也可同一段采集按板端 ms 切窗。使用 py -3 -B stats.py run.jsonl --start 20000 --end 80000，保留窗口后至少 8 秒回执。STAT 首尾差 ps 是到期计划，pt 是成功入队，pc 为窗口内确认。PLAN.reason 为 PERIODIC 或 EVENT，MSG.REPLY 200 按 sid 和 id 去重。仅使用有效覆盖、无丢帧的区间，不能用 PAIR.seq 作计划分母。断网期间的到期计划仍纳入。没有周期时比例为 null。网络及日志丢包可能使观测结果偏低，MQTT 库内部重发未知。
