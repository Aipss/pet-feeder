# 时间字段与可观测性

采用同一设备、同一启动周期的单调时钟。tc 为采集，ts 为推理开始，ti 为推理完成，tv 为视觉发布，tf 为融合开始，tb 为行为完成，tw 为本帧实际引用的碗秤采样时刻。绝对时刻以 ms 记录。独立计时字段以 μs 记录，先除以 1000 再与毫秒比较。主机 USB 接收、UTC 和云端到达分别留在各自时间线上。

|来源|直接观测|可直接计算|可复算或估计|缺失或限制|
|---|---|---|---|---|
|VIS01 S03|帧号、猫狗各自耗时、检测元数据|逐帧模型总和|ROI 和五帧确认可复算，主机接收间隔仅作回放轴|无同步碗重或行为完成时刻|
|W1 D1|报告时刻、tc、tw、infer、ROI 与状态|模型总计时、采样偏差|用第一份同帧报告及安装依据离线复算 A/B，报告时间仅为代理|无可靠 boot_id、ti、tv、tb 或真实在线行为。观测回退只能分段|
|VIS03 B3|tc、ti、ROI 完成、tv、tw、tb、cat_us、dog_us、fusion_us、两条规则、原因码|模型、视觉、完整帧、推理后、融合、同步|连续段可重建确认和规则事件，按窗口原因估计积累|evaluated_ms 不能替代精确 tf。无宠物动作真值|
|INT01-B 最小五字段|frame_id、tc、ti、tb、behavior_valid|视觉、完整帧、推理后区间，可按有效性分层|连续单会话内检查时钟和序号|缺模型分项、纯融合、同步、PRESENT、正例和发布时刻|
|INT01-B 5bbca48 的 @V4|另有 boot、seq、tw、重量及状态、ROI、在场、A/B 与原因、故障和跳过计数|增加同步偏差与设备输出统计。紧随的 @D1 仅同帧同 tc 时取模型总和|连续记录可复算命中到 A/B 输出，及可观测窗口积累|无 tv、tf、fusion_us，不能精确分离确认和融合。采样输出可能跳帧|
|W2|尚无真实日志|按实际字段交集计算|若为 @V4 则沿用上一行|未确认最终镜像、日志开关、连续性和真实时间分布|

INT01-B 核对位置为 logs/int01a-wt 的 firmware/petfeeder/main/integrated.cpp。e2748f8 至 5bbca48 此文件无差异。@V4 为事件快照，随后 @D1 为另读的当前状态，不以其重量替换事件数据。@D1 原始 infer 是两模型微秒之和，D02.1 telemetry 及 frames.csv 已是 ms。

## 统计口径

- T_model = (cat_us + dog_us)/1000。T_visual = ti − tc，与旧列 T_capture_to_infer 同义。T_frame = tb − tc。T_post_inference = tb − ti，含 ROI、状态发布、取快照、等待及行为计算。T_fusion 优先 fusion_us/1000，次选 tb − tf。T_visual − T_model 只表示非模型处理及等待区间。ts − tc 是推理前区间。没有明确调度边界时不报告调度等待。
- signed_skew_ms = tc − tw。正值表示秤样本更早。absolute_skew_ms 为绝对值，统计 >750 ms 的比例。VIS04 原样保留的 replay/alignment.csv 中 skew 方向为 tw − tc，引用时以 VIS05 latency_samples.csv 和 B-F07 为准。秤龄 ≥750 ms 与绝对偏差 >750 ms 是两种不同判据。
- T_roi_confirm 从本段首次有效 ROI 命中帧的 tc 到首次 PRESENT 的 tv。T_A_response、T_B_response 从该 tc 到首次相应 EATING 的 tb。起点为检测可见帧，不能当作宠物真实动作开始。截断片段若以已在场开始，只能解释为片段内观测间隔。无发布时刻时不以 tb 替代 tv。
- T_A_ready_to_positive 从首次确认发布与首次观测到有效低余粮的样本时刻二者较晚者，到首次 A 正例完成。它包含数据可见性和排队时间。低余粮判定沿用原值，不把显示 5.00 g 解释为已知内部位模式。
- T_B_window_accumulation 为持续在场时首个 Window 至首个有效 B 的 tw 差值，属于可见积累跨度，无法保证等于内部选中样本年龄。T_B_ready_fusion 是窗口可用帧两规则合计融合开销，不能单独识别 B 的 CPU 时间。T_B_ready_to_completion 为 tb − max(tv,tw)。T_B_valid_to_positive 从首次有效 B 的 tb 到首个 B 正例。quality.json 的 B_reaccumulations 仅计同段可见失效后再次进入 Window，无法恢复遗漏的内部重置。
- 按会话、启动、实验阶段和回退分段，时间逆序、故障、报告断裂或采集间隔 ≥2 s 截断事件。重复记录不重复计时。seq=1 或 cold=1 单列 cold，表示可见首事件，不能推断上电耗时。ongoing 不保证热稳态。结果含 N、均值、中位、P90/P95/P99、极值、>5000 ms、无效、超时及缺失原因。没有成功输出且观察结束的事件标为截尾，持续超过 5 s 仍无输出单列超时。
- 最小补充建议为 fusion_us。若要精确测确认延迟，再保留 vision_published_ms。优先使用已有 @V4 的 tw、在场和 ROI，在一个短连续片段内记录并保留故障和丢失。无需恢复实验队列。没有这些字段仍可分析三项单帧区间。
