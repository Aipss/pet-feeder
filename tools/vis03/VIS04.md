# VIS04 离线分析

仅处理关闭后的受保护本地会话。Python 3.9+ 标准库。Windows 解压后双击 w1_offline.bat 跑纯模拟，拖放 FIELD 会话 ZIP 或目录做保守分析。无需串口库，禁止上传私有数据。Linux 脚本另需 g++ C++17、项目源码和 Bash。

    python -B analyze_w1.py "FIELD_session.zip"
    python -B analyze_w1.py "records/FIELD_session" -o "new output"
    bash tools/vis03/analyze_w1.sh "FIELD_session.zip" -o "new output"

仅在独立记录已确认整场原碗固定、使用有效去皮和 Rev12 标定、无移碗或外力污染时才加 --installed 启用 D1 代理复算。不要为提高覆盖率添加该参数。若只有部分时段可信，保持默认。缺少精确浮点、原 ADC 有效位、在线确认和完成时间，D1 严格行为仍为 UNKNOWN。B3 单独复算。Windows 仅用 Python，Linux 脚本额外调用 C++ 核对。裸 raw.bin 或 rx.bin 仅作未验证索引。每次输出新目录，严禁写入原会话目录。

summary.json 按时钟段、实验阶段、手动转移汇总。frames.csv 保留所有报告，alignment.csv 标出重复、时差、跳号和不可用原因。rule_a_replay.csv、rule_b_replay.csv 按 mode 与 evidence 分开。image_index.csv 不含图像，只有精确唯一匹配才关联。SVG 使用报告时钟。模拟条件和人工移粮都不能充当真实进食标签。

构建沿用 VIS03 独立副本及本地锁定依赖。分别在干净副本执行 VIS04_MODE=STANDALONE bash tools/vis03/candidate.sh 或 VIS04_MODE=EXPERIMENT_MANUAL bash tools/vis03/candidate.sh。默认实验模式。两者均不允许直接控制喂食。
