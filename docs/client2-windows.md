# CLIENT2 · Windows COM17 单次空载 500 ms

已经烧录 R3 真实版，无需再刷。保留旧目录、原始日志和旧 B1-500.used。不要在旧目录上解压。此次只允许新的 CLIENT2 一次人工申请。严禁复制目录、删除标记、重复授权或直接运行 client 内部模块。

## 1　下载与离线校验

在 Windows PowerShell 使用原有 Python 和 pyserial 环境。从独立交付记录复制新 ZIP 的 64 位摘要。wrk 为原工作站 SSH 别名。

```powershell
$ErrorActionPreference = 'Stop'
Set-Location 'D:\Aipss\current\SmartPetHealthFeed\visual'
$p = 'H05-B1-PWR-R3-500MS-ONCE-CLIENT2'
if ((Test-Path $p) -or (Test-Path "$p.zip")) { throw 'STOP - already exists' }
scp "wrk:/mnt/data/aipss/PetFeeder/dist/windows_flash/$p.zip" .
if ($LASTEXITCODE -ne 0) { throw 'Download failed' }
$hash = (Read-Host 'Paste CLIENT2 ZIP SHA256').Trim()
if ($hash -notmatch '^[0-9a-fA-F]{64}$' -or (Get-FileHash "$p.zip" -Algorithm SHA256).Hash -ne $hash) { throw 'STOP - ZIP mismatch' }
Expand-Archive -LiteralPath "$p.zip" -DestinationPath $p
Set-Location $p
python -B .\b1.py verify --port COM17
if ($LASTEXITCODE -ne 0) { throw 'STOP - package verification failed' }
```

verify 只检查本地文件。将 measurements.csv 复制到包外填写，包内文件保持原样。

## 2　查询与现场门槛

确认目标 COM17 独占、MG996R 物理拔离、电池 B 能随时独立切断、OLED 和双 HX711 正常。不得改跳线、绕过保护或短接控制点。

```powershell
python -B .\b1.py status --port COM17
```

核实真实版 H05-B1-PWR-R3，state=off、fault=pending=0、GPIO1=requested_level=output_latch=input_level=0、GPIO2=input/0、gpio2_mode=input_pd、config_ok=1、lost=write_timeouts=0、inhibit=False。异常或记录不完整即停止。

参考 pad-map.pdf，以 15 U4.1 GND 为参考。仅在完全断电并确认储能释放后固定绝缘测量夹具，不带电移动探针。万用表直流电压档。先记录 06 C40.1 VBAT_B、10 R4.1 Q5 Gate，再核对 08 U6.3 GPIO1（或 09 R3.2）、11 Q5.3 ENA_B、16 U4.2 5V_SERVO 的具体默认电压。这三个待确认的控制和输出点必须符合默认低、低、接近 0 V，读数缺失或异常则暂停。最终上电后重新确认状态。

## 3　单次操作

仅在上述条件满足后执行一次。

```powershell
python -B .\b1.py once --port COM17
```

按提示手动输入 `servo power on 500`。看到本次随机挑战后在 15 秒内手输屏幕显示的完整 GO 字符串，大写 GO、一个普通空格、当前数字。禁止用历史令牌、批量粘贴或脚本代输。两步仅容许首尾普通空格和水平 Tab。输入错误或超时即停。初始命令匹配后、申请前创建本目录 B1-500.used。即使授权错误也不得移除。

记录 LED3 是否短亮。用万用表记录撤销后输出残压、测量时间及物理断电时刻，确保实际断电。灯亮不能证明准确 5 V，灯灭不能证明 0 V。万用表可能漏掉 500 ms 脉冲，静态读数不能证明下降沿、瞬时峰值或回跳。不能安全测量时优先断电，缺失数据记未知。

## 4　紧急停止

任何异常、超时、缺帧、故障、复位、轨压异常或关断不明时立即独立切断电池 B，不等待软件。原终端授权或监测期间可按一次 Ctrl+C 请求尽力 STOP。不要抢占串口。端口空闲后单独请求关闭并查询。

```powershell
python -B .\b1.py off --port COM17
python -B .\b1.py status --port COM17
```

off 发送协议等效关闭命令 servo power off。正常 once 自行 STOP 并查询。off_applied、low_now、fault 分开检查，不能用软件确认替代实际电压。保留当前目录 logs 下 H05-B1-PWR-R3-日期-时间-微秒.log 和同名 JSON、标记、测量表副本和 LED3 观察记录。无论结果如何，停止并等待审核。禁止更长时长、B2、PWM 或舵机动作。
