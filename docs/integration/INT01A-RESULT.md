# INTEGRATION-01A · 2026-12-30

后续协调见 [VIS03、VIS04 与 C04 接收审计](VIS03-C04-REVIEW.md)。称重联网组合、H04 保护与 W2 构建由 C 维护。下文 P 为历史编译实验，后续不沿用。

**准备与基线构建完成。INTEGRATED_SENSE_IOT 部分可编译，正式验收 BLOCKED。INTEGRATED_FULL 未授权。** 未访问串口、复位、烧录、连接真实云或操作执行器。未合入 main、未推送。

独立树位于正式根 logs/int01a-wt，分支 task-00/integration。选 081bd3b，继承 5b5f471 的整套正式固件并带 VIS02 及 VIS03 端侧适配。C/D 的已提交增量主要是主机端，A 是台架配套，没有更完整的正式固件入口。最终合入应分层验证。

* [22 项模块与板证](MODULE-MATRIX.md) · [接口、仲裁及缺口](INTERFACES.md) · [资源与有界验证](RESOURCE-AUDIT.md) · [分支和交接顺序](MERGE-PLAN.md)
* [Git 快照](evidence/git.txt) · [离线构建](evidence/base.txt) · [联网编译](evidence/probe.txt) · [主机测试](evidence/host.txt)

|目标|当前结果|仍缺|
|---|---|---|
|INTEGRATED_SENSE_IOT|B3 离线基线 2962672 B。P 临时生成副本加入 STA、SNTP 和 OneNET，3624016 B，factory 剩 4567984 B。已链接摄像头双模型、双秤、双环境、屏、融合与 USB 遥测|受控的只读仲裁、完整 USB 日志、行为有效确认、云字段与实板内存证据。无私有凭证，未验证在线|
|INTEGRATED_FULL|未创建可执行配置。继承上项后还需实际供电、舵机和出粮闭环|A 的单一硬件端口、可靠关断及机械反馈、授权、D 实际量测与控制器安全恢复、精度验证|

两个名称均为目标定义。原 board/board.hpp 的 H04 与 tools/demo01/sense/sense.cpp 都要求离线，直接叠加 sdkconfig 不成立。tools/integration/probe.sh 仅在独立生成副本将两处离线条件替换为强制网络、时间、OneNET 开启且远控关闭，并修正嵌入 CA 的相对路径。保留 H01、供电抑制、禁止舵机和出粮条件。feeding/Kconfig 依赖 DISPENSE，关闭时 feeding.hpp 返回 Disabled，install_clock 为空。两 ELF 均未发现 Controller 或执行器实现。探针仅供静态评估，未注册或批准安装。

## 复现与证据

仅在新独立工作树运行，R 为正式根，依赖沿用其本地锁定缓存与公开 CA，禁止复制私有头。以下为本次命令的相对路径形式，候选脚本拒绝覆盖已有 stage，探针目录同样须全新。

```bash
R=$(realpath ../..)
F=firmware/petfeeder
mkdir -p "$F/build"
cp -a "$R/$F/managed_components" "$F/"
timeout 900 bash -c 'source ~/esp/esp-idf/export.sh && bash tools/vis03/candidate.sh'
timeout 600 bash -c 'source ~/esp/esp-idf/export.sh && bash tools/integration/probe.sh "$1"' _ "$R/certificate.pem"
cmake -S "$F/tests" -B "$F/build/host" -DCMAKE_BUILD_TYPE=Release
timeout 180 cmake --build "$F/build/host" -j 10
timeout 120 ctest --test-dir "$F/build/host" --timeout 15 --output-on-failure
```

构建日志在 firmware/petfeeder/build/{base,probe,host}.log。vis03-target 和 int01a/idf 各保留 sdkconfig、map、ELF、bin 和 nm -C 符号，摘要已脱敏。无依赖升级。历史证据不能替代此次实测。

* CTest 48/48。按 B 交接 mock.sh 以 g++ 编译 device_test.cpp、device.cpp、behavior.cpp，10 秒超时。分析 7 条记录、2 次预期丢失，状态与 CRC 解析通过。
* git archive 导出 2282a88 的 tools 与固件组件到 build/check，运行 bash tools/feeding/regress.sh dtest，99 行 PASS，仅模拟。tests 下 python3 -B -m unittest -v field_test sense_test 指定本地 R3_FILE 重跑 27/27。首次未指定历史时跳过 1 项。未采集新数据。
* 将 D tests/{sim,bridge}.py 放入 dtest/scripts，D01_HOST 指向该隔离输出。C 初跑沙箱限制 127.0.0.1，允许回环后 2d5e5ba 29/29。再导出 fd28056 到 build/check/current，VIS02_EVENTS 指向 B 交接 vision_behavior_events.jsonl。tools/iot 下 python3 -B -m unittest -v 30/30，node tests/ui.js 与 node tests/live_ui.js 通过。D 的 contracts.py 初用 VIS01 夹具被拒，换正确 VIS02 合成文件后四线合同通过。保留 c04.log、d.log、d2re.log、contracts2.log、mock.log。
* W1 只运行 test_w1.py 的 Fake。IDF 环境 esptool 4.14.0 与测试替身 encrypted_write 参数不兼容。用 IDF Python 的 pip install --no-deps --target firmware/petfeeder/build/w1-deps esptool==4.9.0，单进程 PYTHONPATH 指向该目录后虚拟 6 例通过。w1-test.log 的写入、复位和校验失败均属内存模拟与故障注入。未运行安装入口。
