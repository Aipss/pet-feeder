# VIS03 离线工具与 SENSE 候选

Windows 解压至 D:\Aipss\current\SmartPetHealthFeed\visual\ 下独立目录。Python 3.9+ 标准库。双击 windows.bat 自检，或把 D02 关闭后留存的 rx.bin 副本拖到该批处理，输出在输入旁新目录。无串口、发包、联网或复位功能。Linux 可用 python3 替换 py -3。

    py -3 analysis.py verify
    py -3 analysis.py analyze "rx.bin" "分析 01" --source MANUAL_WEIGHT_TRANSFER
    py -3 analysis.py analyze "rx.bin" "分析 02" --empty 1:10000:30000
    py -3 analysis.py analyze "rx.bin" "独立评估" --source REAL_PET_BEHAVIOR --truth labels_checked.csv

parse、replay、analyze、export 统一执行解析复算与导出。每次用新目录。--empty 示例数值必须换成人工确认的段号、起止设备毫秒。D1 与 B3 段号独立，混合时空碗按 B3。D1 只能做对齐筛查，旧 DATA 只做索引。不要将 USB 接收时刻视为采样时刻。检查 summary.json 的损坏、丢失、缺段、比较分母，结合 frames.csv、latency.csv、episodes.csv 和 SVG。只有 B3 能复算行为。未经确认保持 UNKNOWN。合成样本只做软件自检。

真实标签按 labels.csv 的 sample_id 核对同一原视频和时间轴，独立标注 EATING、NOT_EATING 或 EXCLUDE，填写 source_video_id、annotator 和同一 split。每个独立进食事件仅在一个锚帧选填一次 onset_ms 和 end_ms，由同步视频换算到本次设备时钟。提前截断或缺段的事件不作完成计时。私有素材只留现场。

开发分支在独立干净副本使用锁定依赖及 ESP-IDF v5.5.4，执行 bash tools/vis03/candidate.sh。此命令只构建，不烧录。仅在生成的 DEMO-01-SENSE 源码中启用 B3。禁止用于正式控制。Windows 离线包不含构建脚本。
