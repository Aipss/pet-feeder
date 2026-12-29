# H03-C 正式双栏仪表盘 · 2026-12-20

软件 PASS。D 初版 0cbed5caa 的 OLED 实屏由用户确认符合要求。双 UART 持续更新与视觉共存 PASS。单路停报恢复和扩栈版实机 NOT TESTED。

## 实际帧缓冲

下列 PNG 是主机调用固件绘图函数的 1 位点阵，点击看 128×64 原图。预览中的数值仅为测试输入。D 的示例来自 B1 首帧，联网、重量、可信时间与喂食记录均不可用。

| 模拟完整 | 当前 D 配置 |
|---|---|
| [![完整](reference/h03c-full-6x.png)](reference/h03c-full.png) | [![当前](reference/h03c-current-6x.png)](reference/h03c-current.png) |
| ROOM 过期 | 最长字段压力测试，非传感器量程 |
| [![单路](reference/h03c-room-off-6x.png)](reference/h03c-room-off.png) | [![边界](reference/h03c-edge-6x.png)](reference/h03c-edge.png) |

[双路无效](reference/h03c-empty-6x.png)。x=63 分隔主栏，y=48 分隔页脚。顶部沿用 16×16 汉字，重量双倍数字，TEMP 与 RH 横排。重量取整仅用于显示，未标定或超出可显示范围用 ---g。左栏 HOPPER/TANK，右栏 BOWL/ROOM。read_weight、read_environment_pair 分别处理过期，后者两路独立 3500 ms。约每秒检查，内容改变或 10 秒健康检查才发送。延用 1024 B 缓冲、I2C0、GPIO41/42、100 kHz、0x3C，失败每 3 秒重试。

V+ 表示 read_vision 返回有效快照，包含未检测到宠物的情况。V- 表示已有帧但无效，V? 表示尚无帧。N- 为网络关闭，N+ 在启用 OneNET 时要求 IP 有效且云端 Online，未启用云时表示 Wi-Fi 有 IP。N? 表示未确认连接。F:OPEN 需要硬件确认、手动或自动许可、无故障锁及舵机已使能配置和布防。当前 D 保持 F:LOCK。无执行命令。

时间只读取 read_time 的 Synced 且 utc_valid 快照，CONFIG_PETFEEDER_DISPLAY_UTC_MINUTES 默认 480，不修改 UTC。未同步显示 --:-- 和 --/--/--。FeedingState 的请求、结果、冷却及账本日均不能确定完成时刻，没有可用下次计划，两个字段保持 --。未写 NVS。上次、下次的 m/h 在完整模拟图表示距今分钟和小时。

## 构建与验证

GitHub main 查询值 9fd449705604ec624a067127520b51b892c93ff5。本地 .git 为空，HEAD、分支、dirty 与远端一致性均未知。使用工作区正式驱动。保留 [源码快照差异](../logs/h03c-dashboard.diff)。

```bash
source ~/esp/esp-idf/export.sh
cd firmware/petfeeder
cmake -S tests -B build/host-dashboard -DCMAKE_BUILD_TYPE=Release
cmake --build build/host-dashboard --parallel 8
ctest --test-dir build/host-dashboard --output-on-failure
bash build_deploy.sh D
cd ../..
python3 tools/deploy/dashboard_preview.py
python3 tools/deploy/package.py firmware/petfeeder/build/h03c-dashboard-D dist/windows_flash/D.zip
python3 tools/deploy/check.py
```

[主机 15/15，物模型 2/2](../logs/h03c-dashboard-host.log)。页面测试检查模拟场景的重复像素写入、越界、字段来源、单路和双路过期及恢复。[ESP-IDF v5.5.4 构建](../logs/h03c-dashboard-final.log) 使用 [实际 sdkconfig](../firmware/petfeeder/build/h03c-dashboard-D/sdkconfig)，仅启用 Deploy、SSD1309 和 UART_ENVIRONMENT 三个项目开关。应用 2,931,680 B，相对 B1 2,928,128 B 增加 3,552 B。静态 DIRAM 127,651 B，相对 127,235 B 增加 416 B。[哈希及包校验](../logs/h03c-dashboard-check.log)。

[编译器栈帧](../logs/h03c-dashboard-stack.log) run 1888 B、set_clock 80 B、draw_column 80 B、render_dual_dashboard 48 B。各函数静态值不代表峰值。初版使用 4096 B 任务栈，未增任务、堆字体或浮点 printf。B1 参考 internal min 92607 B、OLED stack_min 764 B、Vision 2956 B。新版本动态数据待测。

## Windows ESP-IDF PowerShell

确认舵机物理断电、USB 供电隔离条件、目标 ESP32-S3、COM17 独占和旧包可用。解压到新目录，失败即停。仅写构建列出的三个镜像，保留 NVS。

```powershell
$Ssh = 'aipss@LINUX_HOST'
$Root = '/mnt/data/aipss/PetFeeder'
$Dir = "H03C-$(Get-Date -Format yyyyMMdd-HHmmss)"
New-Item -ItemType Directory -Path $Dir | Out-Null
Set-Location $Dir
scp "${Ssh}:${Root}/dist/windows_flash/D.zip" .
if ($LASTEXITCODE -or (Get-FileHash .\D.zip).Hash -ne 'a97677d8dcd8a460e6b7a744b61a8851e9271e0a39ecba878880e3a0f335ea21') { throw 'Download or SHA256 failed' }
Expand-Archive .\D.zip .\D
Set-Location .\D
.\flash.ps1 -Profile D -Port COM17
if (!$?) { throw 'Flash failed' }
.\capture.ps1 -Port COM17
if (!$?) { throw 'Capture failed' }
Rename-Item .\h03a.log h03c-D-stack.log
Select-String .\h03c-D-stack.log -Pattern 'ELF file|uart_env|SSD1309|vision:|locked'
scp .\h03c-D-stack.log "${Ssh}:${Root}/logs/h03c-D-stack.log"
```

等待烧录后 COM17 恢复再采集，提示后按一次 EN，150 秒。核对 ELF 前缀 36760d275、锁定、屏幕与预览一致、两路每 10 秒 sample_time_ms 和 parsed 持续递增、bad 无增长、视觉帧号持续递增及内存余量。安全条件允许时分别模拟单路停报超过 3500 ms 加一次刷新周期，另一栏须继续更新，恢复后自动显示。不要带电改接供电线。

回滚时在另一空目录下载原包，使用原配脚本。
```powershell
scp "${Ssh}:${Root}/firmware/petfeeder/build/deploy-D/PetFeeder-H03B1-D-Windows.zip" .
Expand-Archive .\PetFeeder-H03B1-D-Windows.zip .\B1
Set-Location .\B1
.\flash.ps1 -Profile D -Port COM17
```

## 12 月 20 日回传与扩栈
[初版日志](../logs/h03c-D.log) · [统计](../logs/h03c-D-summary.txt)。14 次采样报告中两路时间戳和累计解析数均递增，各至 142 帧，valid=1、bad=0。视觉至 320 帧，栈余量 2956 B。内部堆最低 92191 B，OLED 最低仅 188 B，未见溢出。原包保留在 dist/windows_flash/D-0cbed5caa.zip，原构建文件在 firmware/petfeeder/build/h03c-0cbed5caa/。
当前 D.zip 仅将正式双环境 OLED 任务栈改为 5120 B，运行时多申请 1024 B 内部 SRAM，静态 DIRAM 及应用大小不变。[构建](../logs/h03c-stack-build.log) · [校验](../logs/h03c-stack-check.log) · [主机](../logs/h03c-stack-host.log)。按上方更新后的命令采集新日志，复核栈余量和单路恢复。

2026-12-20 [最终验收与交接](h04a.md) 覆盖旧待测状态。D 36760d275 核心、扩栈、TANK 隔离、双路及 OLED 恢复 PASS，ROOM 反向 NOT TESTED。E 双 HX 原始采样软件 PASS，实机 NOT TESTED，BLOCKED 等待 Windows COM17 和供电隔离验证。
