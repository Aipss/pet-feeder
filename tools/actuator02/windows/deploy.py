"""ACT02A: attended, isolated GPIO1 diagnosis only. Default is offline verification."""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
import json
import os
import time
import re
from pathlib import Path
import subprocess
import sys

from diagnostic import PROFILE,Session,export,replay,require,summary,gpio_ok,loss

ROOT=Path(__file__).resolve().parent
PORT="COM17"
APP="5111646ad7e8f16da2de2d7105e14590917d848db616901bd5065566e56e56f5"
PART="0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e"
PREVIOUS="d1540c4d9080ad09b36eef822b4d3437259a4ac646dc2adc59df529e5328b4fe"
POINTS=["U4.2","C40.1","R3.2","R4.1","Q5.3"]
BOARD="7b2f4c4193463acd1e34b13319c74d2827021ec11f9621c40ce7699093457441"
BOOT="9a399dce278082fe3860fc23ec30ebea3bfa922a3ca5937ed8e82be414057266"
FILES=set("deploy.py diagnostic.py flash.ps1 README.md gpio-diag.bin bootloader.bin partition-table.bin example-sim.log isolation.csv pad-map.pdf manifest.json audit.txt test_offline.py".split())
MANIFEST=dict(profile=PROFILE,app_sha256=APP,app_bytes=2980736,offset=65536,bootloader_offset=0,
              partition_offset=36864,bootloader_sha256=BOOT,partition_sha256=PART,
              port=PORT,chip="esp32s3",flash="dio/80m/16MB",write="app-only",
              previous_sha256=PREVIOUS,window_ms=100,attempts=1,
              scope="BATTERY_B_REMOVED_AND_SERVO_REMOVED",pwm=False,rail="unknown")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify():
    entries={}
    for row in (ROOT/"SHA256SUMS").read_text(encoding="ascii").splitlines():
        h,n=row.split("  ",1)
        require(n not in entries and Path(n).name==n and digest(ROOT/n)==h,"invalid file "+n)
        entries[n]=h
    require(set(entries)==FILES,"package contents")
    m=json.loads((ROOT/"manifest.json").read_text(encoding="utf8"))
    require(m==MANIFEST,"manifest mismatch")
    require(entries["gpio-diag.bin"]==APP and (ROOT/"gpio-diag.bin").stat().st_size==m["app_bytes"]
            and entries["bootloader.bin"]==BOOT and entries["partition-table.bin"]==PART,
            "unrecognized image")
    return m


def measurements(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    require([r["point"] for r in rows]==POINTS and all(r["V"]=="0" and r["B_removed"]=="YES"
            and r["servo_removed"]=="YES" for r in rows),"isolation record mismatch")
    return dict(BATTERY_B_STATIC_ISOLATION="PASS",dynamic_power="HOLD",servo="BLOCKED")


def serial_matches(value):
    cleaned=re.sub("[:-]","",(value or "").upper())
    return sha256(cleaned.encode()).hexdigest()==BOARD


def identity(expected):
    from serial.tools import list_ports
    matches=[p for p in list_ports.comports() if p.device.upper()==PORT]
    require(expected==BOARD and len(matches)==1 and (matches[0].vid,matches[0].pid)==(0x303a,0x1001),
            "expected one Espressif USB Serial/JTAG COM17")
    sn=matches[0].serial_number
    if not serial_matches(sn):
        # Composite USB parents can have colon-separated serials discarded by pySerial.
        cmd=r"""
        $ErrorActionPreference='Stop'
        $p=@(Get-CimInstance Win32_SerialPort -Filter "DeviceID='COM17'")
        if ($p.Count -eq 1) {
            $id=$p[0].PNPDeviceID
        } else {
            $ports=@(Get-PnpDevice -PresentOnly -Class Ports | Where-Object { $_.FriendlyName -match '\(COM17\)$' })
            if ($ports.Count -ne 1) { exit 2 }
            $id=$ports[0].InstanceId
        }
        for ($i=0; $i -lt 4; $i++) {
            if ($id -match '^USB\\VID_303A&PID_1001\\([^\\]+)$') { $Matches[1]; exit 0 }
            $id=(Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_Parent).Data
        }
        exit 3
        """
        out=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",cmd],
                           check=True,capture_output=True,text=True,timeout=10)
        require(serial_matches(out.stdout.strip()),"board serial mismatch; do not bypass")


def plan(major,folder):
    require(major in (4,5),"unsupported esptool")
    base=[sys.executable,"-m","esptool","--chip","esp32s3","--port",PORT,"--baud","460800",
          "--connect-attempts","1"]
    read,write=("read_flash","write_flash") if major==4 else ("read-flash","write-flash")
    return [(base+[read,"0x9000","0xc00",str(folder/"partition.bin")],PART),
            (base+[read,"0x10000","2989520",str(folder/"previous.bin")],PREVIOUS),
            (base+[write,"0x10000",str(ROOT/"gpio-diag.bin")],None)]


def deploy(major,folder,expected,check,runner):
    for i,(cmd,expected_sha) in enumerate(plan(major,folder)):
        if i:
            # Wait for re-enumeration, never retry a flash command.
            time.sleep(3)
        check(expected)
        if expected_sha is None:
            require(digest(ROOT/"gpio-diag.bin")==APP,"image changed")
        with (folder/f"stage-{i}.log").open("xb") as log:
            runner(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
        if expected_sha:
            require(digest(Path(cmd[-1]))==expected_sha,"unexpected partition or previous application")


def output_dir():
    p=ROOT/"logs"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    p.mkdir(parents=True)
    return p


def hardware(action):
    require(sys.platform=="win32" and sys.stdin.isatty(),"interactive Windows required")
    import serial
    require(serial.__version__.startswith("3."),"use ESP-IDF Python with pySerial 3.x")
    state=Path(os.environ["LOCALAPPDATA"])/"PetFeeder"/"ACT02-GPIO-DIAG"
    state.mkdir(parents=True,exist_ok=True)
    marker=state/"ACT02-DIAG.used"
    receipt=state/"installed.sha256"
    attempted=state/"ACT02-FLASH.used"
    if action in ("flash","once"):
        require(not marker.exists(),"diagnostic already reserved; keep evidence")
    if action=="flash":
        require(not attempted.exists() and not receipt.exists(),"flash already attempted")
    else:
        require(receipt.read_text(encoding="ascii")==APP,"missing ACT02 installation receipt")
    if action!="stop":
        require(input("COM17 exclusive, battery B and servo physically unplugged. Type B-OUT SERVO-OUT > ")
                =="B-OUT SERVO-OUT","cancelled")
    identity(BOARD)
    folder=output_dir()
    print("Logs:",folder,flush=True)
    if action=="flash":
        from importlib.metadata import version
        major=int(version("esptool").split(".")[0])
        plan(major,folder)
        require(input("RESET destroys R3 RAM latch. Confirm archived fault. Type RESET R3 FLASH ACT02 > ")
                =="RESET R3 FLASH ACT02","cancelled")
        verify()
        attempted.touch(exist_ok=False)
        deploy(major,folder,BOARD,identity,subprocess.run)
        receipt.write_text(APP,encoding="ascii")
        print("App-only flash complete. No excitation. Keep B and servo unplugged. Check status separately.")
        return
    with (folder/"rx.log").open("xb") as rx,(folder/"io.jsonl").open("x") as trace:
        try:
            with serial.Serial(port=None,baudrate=115200,timeout=.005,write_timeout=.04,
                               xonxoff=False,rtscts=False,dsrdtr=False) as p:
                p.dtr=False
                p.rts=False
                p.port=PORT
                p.open()
                s=Session(p,rx,trace)
                d=s.run(action,ask=s.console,reserve=lambda:marker.touch(exist_ok=False))
        except (Exception,KeyboardInterrupt) as exc:
            (folder/"failure.json").write_text(json.dumps(dict(action=action,
                result="SHUTDOWN_UNCONFIRMED",detail=str(exc),retry=False)),encoding="utf8")
            raise
        export(d,folder/"summary")
        print(summary(d))
        require(not d["fault"] and not d["GPIO1"] and not d["output_latch"] and
                gpio_ok(d) and not loss(d) and d["state"]=="off","abnormal result; retain evidence")
        if action=="once":
            require(d.get("digital_only") and d.get("complete_exchange"),"incomplete result; no retry")
        if action=="status" and d["id"]==0 and d["samples"]==0 and d["reason"]=="idle":
            print("PRISTINE OFF / GPIO2 INPUT_PD. Check physical isolation before separate one-shot command.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",nargs="?",default="verify",
        choices=["verify","review","parse","flash","status","stop","once"])
    parser.add_argument("file",nargs="?",type=Path)
    args=parser.parse_args()
    m=verify()
    if args.action=="verify":
        print("OFFLINE VERIFIED / ISOLATED ONLY / NO COM",m["app_sha256"])
    elif args.action in ("review","parse"):
        require(args.file,"provide a file")
        if args.action=="review":
            print(json.dumps(measurements(args.file),indent=2))
        else:
            d=replay(args.file)
            folder=output_dir()
            export(d,folder/"summary")
            print(folder)
            print(summary(d))
    else:
        require(not args.file,"unexpected argument")
        hardware(args.action)


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,EOFError,KeyError,KeyboardInterrupt,subprocess.SubprocessError) as exc:
        sys.exit("STOP / HOLD / "+str(exc))
