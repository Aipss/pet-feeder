# 复现

工作站根 R=/mnt/data/aipss/PetFeeder。交付目录运行 sha256sum -c MANIFEST.sha256。完整包只含分析所需源码子集，原始历史数据仍引用工作站受保护目录。命令在交接目录、独立新输出路径执行。Python 3.9+、NumPy、Matplotlib、Pillow、Noto Sans CJK，冻结 Linux 入口另需 g++ C++17 与 bash。SVG 保留文字，编辑端需要 CJK 字体。

    export R=/mnt/data/aipss/PetFeeder
    export J="$PWD/wt/tools/vis05" B="$R/handoff/20261230/B"
    export L="$R/handoff/20261229/B/VIS01-20261229T132744Z"
    export MPLCONFIGDIR="$PWD/tmp" XDG_CACHE_HOME="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
    mkdir -p tmp
    python3 "$J/generate_figures.py" --input "$R" --output tmp/figures
    python3 "$J/analyze_latency.py" "$L/latency_samples.csv" tmp/S03
    python3 "$J/analyze_latency.py" "$B/VIS03-20261229T170831Z/synthetic.log" tmp/sim_timing
    python3 "$J/behavior_stats.py" "$B/VIS02-20261229T164927Z/replay.csv" tmp/history
    python3 "$J/behavior_stats.py" "$B/VIS03-20261229T170831Z/synthetic_out/frames.csv" tmp/sim
    python3 "$J/annotation.py" index "$L/annotations.csv" tmp/blind
    python3 "$J/test_evidence.py"
    bash "$J/field.sh" "$B/VIS04-20261229T181556Z/SYNTHETIC.zip" tmp/check_strict
    bash "$J/field.sh" "$B/VIS04-20261229T181556Z/SYNTHETIC.zip" tmp/check_sim --installed

最后两项仅验证已有合成场景。真实 ZIP 使用 bash "$J/field.sh" 输入包 新目录。先 sha256sum 核对总控摘要。没有独立固定安装依据不得添加 --installed。输出只留受保护项目本地。标准化计时使用 python3 "$J/analyze_latency.py" 整机.jsonl 新目录 --mapping "$J/mapping.json"。仅允许同一启动单调时钟，映射方向为标准字段到原字段。对 W1 分析输出单独绘图时传 --input 新目录/replay，使用新的 --output 路径。

盲标先阅读 ANNOTATION_GUIDE.md。评分使用 python3 "$J/annotation.py" score annotation_index.csv labels.csv predictions.csv 评分新目录。仅真实两类标签齐备时以评分目录为 generate_figures.py 的 --input 生成 B-F08。没有任何真实行为分数归档。盲标网页只核查 JS 语法，未验证用户浏览器。

## 增量复现

以下命令沿用上文变量，每次使用空的新输出路径。自动发现只扫描一次。外部摘要文件以 ZIP 文件名为键、SHA256 为值。安装证明文件以会话 ID 为键、经核实的全程安装依据编号为值。没有证明时省略对应参数。自动入口先运行严格版，只有提供安装依据时才另存离线代理版。摘要不匹配拒绝，未提供独立摘要的分析保持来源待核实。

    python3 "$J/discover_w1.py" --out tmp/discovery
    python3 "$J/discover_w1.py" --out tmp/verified --expected hashes.json --installation installed.json
    python3 "$J/analyze_latency.py" monitor.log tmp/timing
    python3 "$J/behavior_stats.py" tmp/timing/V4.csv tmp/behavior
    python3 "$J/generate_figures.py" --input tmp/timing --output tmp/w2plots --v4-source REAL_DEVICE
    python3 "$J/flow.py" tmp/design
    (cd "$J" && python3 -m unittest -v test_evidence test_addendum)

仅对经过核验的设备日志指定 REAL_DEVICE。合成协议测试必须用 SYNTHETIC。每一独立实验片段分文件输入，禁止跨会话拼接。V4.csv 只在原始日志含 @V4 时产生。时钟口径见 TIMING_OBSERVABILITY.md。报告图表可从已有 CSV 编辑，完整再生成需接入本地历史交接目录。打包用 python3 release.py，结果用 sha256sum -c MANIFEST.sha256 核验。
