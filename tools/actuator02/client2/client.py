"""ACT02A CLIENT2. No flash or reset. Default action verifies the archive offline."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from board import APP, BOARD, PORT, identity
from diagnostic import PROFILE, Session, export, replay, require, summary, pristine, loss, gpio_ok

ROOT=Path(__file__).resolve().parent
FILES={"example-sim.log","README.md","board.py","client.py","diagnostic.py","test_offline.py","manifest.json"}
MANIFEST=dict(profile=PROFILE, client=2, installed_app=APP, port=PORT, flash=False,
              window_ms=100, attempts=1, battery_B_removed=True, servo_removed=True)


def verify():
    seen=set()
    for line in (ROOT/"SHA256SUMS").read_text(encoding="ascii").splitlines():
        h,n=line.split("  ",1)
        require(n in FILES and n not in seen and sha256((ROOT/n).read_bytes()).hexdigest()==h,
                "invalid package member "+n)
        seen.add(n)
    require(seen==FILES and json.loads((ROOT/"manifest.json").read_text())==MANIFEST,
            "wrong client or missing files")


def output_dir():
    p=ROOT/"logs"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    p.mkdir(parents=True)
    print("Logs:",p,flush=True)
    return p


def check_install(state,action):
    marker=state/"ACT02-DIAG.used"
    require((state/"installed.sha256").read_text(encoding="ascii")==APP,"missing installation receipt")
    if action=="once":
        require((state/"ACT02-FLASH.used").is_file() and not marker.exists(),
                "missing flash marker or attempt already reserved. Do not delete markers.")
    return marker


def hardware(action):
    require(sys.platform=="win32" and sys.stdin.isatty(),"interactive Windows required")
    import serial
    require(serial.__version__.startswith("3."),"use pySerial 3.x")
    marker=check_install(Path(os.environ["LOCALAPPDATA"])/"PetFeeder"/PROFILE,action)
    if action!="stop":
        require(input("COM17 exclusive, battery B and servo unplugged. Type B-OUT SERVO-OUT > ")
                =="B-OUT SERVO-OUT","cancelled")
    identity(BOARD)
    folder=output_dir()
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
            trace.flush()
            evidence=[json.loads(line) for line in (folder/"io.jsonl").read_text().splitlines()]
            writes=[bytes.fromhex(e["hex"]) for e in evidence if e["event"]=="attempt"]
            arm=any(b.startswith(b"diag arm ") for b in writes)
            go=any(b.startswith(b"diag GO ") for b in writes)
            result="SHUTDOWN_UNCONFIRMED" if go or action=="stop" else "NO_GO_ATTEMPT"
            (folder/"failure.json").write_text(json.dumps(dict(action=action,arm_attempted=arm,
                go_attempted=go,result=result,detail=str(exc),retry=False)),encoding="utf8")
            raise
    export(d,folder/"summary")
    print(summary(d))
    if action=="status" and d.get("stable_preflight") and pristine(d) and not marker.exists():
        print("PRISTINE OFF / TWO STATUS FRAMES STABLE / NO ARM / NO GO")
        return
    if action=="once":
        require(d.get("complete_exchange") and d.get("digital_only"),"HOLD. Save diagnostic evidence. Do not repeat.")
    require(not d["fault"] and not d["GPIO1"] and not d["output_latch"] and
            gpio_ok(d) and not loss(d) and d["state"]=="off","abnormal result; retain evidence")
    print("No further trial. Keep battery B and servo unplugged.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",nargs="?",default="verify",choices=["verify","parse","status","once","stop"])
    parser.add_argument("file",nargs="?",type=Path)
    args=parser.parse_args()
    verify()
    if args.action=="parse":
        require(args.file,"provide rx.log")
        d=replay(args.file)
        export(d,output_dir()/"summary")
        print(summary(d))
        return
    require(not args.file,"unexpected argument")
    if args.action=="verify":
        print("ACT02A CLIENT2 VERIFIED / OFFLINE / NO COM / NO FLASH")
    else:
        hardware(args.action)


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,EOFError,KeyError,KeyboardInterrupt,subprocess.SubprocessError) as exc:
        sys.exit("STOP / HOLD / "+str(exc))
