# W3 Windows 操作卡

WINDOWS_UNVERIFIED · HARDWARE_UNVERIFIED。仅总控分配 W3 后现场人员可操作。D 独占期间仅可执行离线命令。只用原 Windows 账户。先核对外部发布的 SHA256，解压到全新目录，勿把日志写入工具目录。保留 W1/W2、ACT04 和 R1 原目录、回执、故障和所有 .used/.review。禁止清锁、全擦、回写 NVS、复制旧许可。保留原授权记录，不将设备备份或日志上传公开服务。

## 离线阶段

在新解压的 W3 目录打开 PowerShell。下列两个解释器分别选择已安装的环境，不更改任何现有 Python。第一项为 W1 原环境（3.10–3.12，esptool 4.9.0，pyserial 3.5），第二项为原 R1（3.13.12，pyserial 3.5，cryptography 46.0.7，原 esptool 5.3.dev2 不参与恢复）。

    $fw = Read-Host 'W1 python.exe absolute path'
    $r1py = Read-Host 'R1 python.exe absolute path'
    & $fw -I -B -c "import sys,serial,importlib.metadata as m;print(sys.version,serial.VERSION,m.version('esptool'))"
    & $fw -I -B .\restore.py
    & $fw -I -B .\restore.py plan --source SENSE --target ACT04
    Get-ChildItem "$env:LOCALAPPDATA\PetFeeder\W1" -Directory
    $w1 = Read-Host 'Full path of the successful W1 timestamp folder'
    & $fw -I -B .\restore.py plan --source SENSE --target ACT04 --backup $w1

每步非零退出即停。无备份的 plan 只解释转换。选取 W1 成功目录，禁止用下载预检目录、部分备份或合成文件。确认 W2 私有归档、已知镜像及审计链可用。若历史未确认、故障锁存可能因复位丢失，停止交总控。

## 仅 W3 正式换版授权后

确认 COM17 已移交、串口独占、供电稳定、B 与舵机拔离、账户私有磁盘有充足空间。进入下载模式即可能复位。首个提示仅在允许复位后确认。工具检查实际芯片与镜像，在 %LOCALAPPDATA%\PetFeeder\W3\时间戳 保存受限全片当前备份与源 APP，再次人工确认后单次写。已是目标时跳过写入，仍会进入下载模式及复位。只选获批的一个方向，禁止整段粘贴或失败后自行重试。

    & $fw -I -B .\restore.py restore --port COM17 --source SENSE --target ACT04 --backup $w1

若现场明确已经是 ACT04，可用 --source ACT04 --target ACT04。仅在总控另批回切时使用下行。

    & $fw -I -B .\restore.py restore --port COM17 --source ACT04 --target SENSE --backup $w1

任何中断、无 readback.json 或无 reset-requested.json 均停止。保留私有目录和控制台，可能停留于下载模式。工具不回滚、不自动执行下一步。回到 SENSE 时由 D 核对实际双秤版本及状态，不运行 ACT 预检。

## 恢复 ACT04 后的独立预检

使用未带许可的原始 R1 干净解压目录，保留旧目录和原账户标记。仅在允许只读预检时执行。保持 B、舵机断开。

    $r1 = Read-Host 'R1 directory containing bench.py'
    & $r1py -I -B .\review.py --preflight $r1

调用原版 bench.py preflight，原版待审通常退出 2。只接受唯一新生成的请求，并记录在 W3 审计目录。将打印的 R1 logs\时间戳\review-request.zip 交给审核人。无预检、旧 boot、启动变化、回执不一致、故障或历史使用均不能授权。每次重启后重新认定当前请求。审核人只对独立确认的当前启动使用 --current。没有该证据时省略此项。

    $current = Read-Host 'Confirmed latest request ZIP path'
    $request = Read-Host 'Request ZIP to inspect'
    & $r1py -I -B .\review.py $request --current $current --field .\field.json --save "$env:LOCALAPPDATA\PetFeeder\review-$([guid]::NewGuid()).json"

可选 --ticket 指定本地许可验签、--decision REJECTED 记录拒绝、--observed 指定原 R1 observed.json。人工字段可在包外另存副本，未知填 null 或 UNKNOWN。此工具不签发、不放行动作。只有独立审核后才可使用原 R1 签名机制；本轮拒绝真实运动。未来获准动作后，私下归档包含 motion-start.json 的完整 R1 logs\时间戳（含 preflight、原始帧、summary、capture、observed），无独立电气证据保留 INCOMPLETE。
