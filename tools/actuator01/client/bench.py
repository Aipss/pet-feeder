"""ACT01 Windows offline console. No serial port, network or flash entry point."""
import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import secrets
import statistics
import sys
import time

from flap_gate import Calibration
from protocol import Session
from simulation import SCENARIOS, simulate

HERE=Path(__file__).resolve().parent
TRIAL="trial_id timestamp profile pulse_us duration_ms direction rotation_observed stop_observed stop_mode hopper_before_g hopper_after_g bowl_before_g bowl_after_g supply_voltage fault notes revolutions coast_ms".split()
MECHANICAL="trial_id profile initial_closed open_pulse_us actual_open_ms close_pulse_us actual_close_ms opening_direction closing_direction drift coast stall power_off_position confirmed_closed notes".split()
FEED="trial_id profile target_g hopper_before_g hopper_after_g bowl_before_g bowl_after_g action_success closure_proof notes".split()


def save_csv(file,rows,keys=None):
    with file.open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=keys or list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def templates(folder):
    folder.mkdir(parents=True,exist_ok=True)
    for name,keys in (("unloaded",TRIAL),("mechanical",MECHANICAL),("dispense",FEED)):
        save_csv(folder/(name+".csv"),[dict(trial_id=i,profile="FIELD") for i in range(1,11)],keys)
    with (folder/"calibration.json").open("x",encoding="utf8") as f:
        json.dump(asdict(Calibration()),f,indent=2)


def statistics_report(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    doses,errors,actions,details=[],[],[],[]
    seen=set()
    for r in rows:
        if not any(r.get(k) for k in FEED[2:8]):
            continue
        if r["profile"]!="FIELD" or not r["trial_id"] or r["trial_id"] in seen or r["action_success"] not in ("0","1"):
            raise ValueError("need unique FIELD IDs and action_success 0/1")
        seen.add(r["trial_id"])
        target,h0,h1,b0,b1=[float(r[k]) for k in FEED[2:7]]
        if not 5<=target<=50 or not all(math.isfinite(v) and 0<=v<=100000 for v in (h0,h1,b0,b1)):
            raise ValueError("invalid measurement")
        loss,gain=h0-h1,b1-b0
        doses.append(loss)
        errors.append(abs(loss-target))
        actions.append(int(r["action_success"]))
        details.append(dict(trial_id=r["trial_id"],dispensed_g=loss,received_g=gain,
                            mass_difference_g=loss-gain,error_g=loss-target))
    if not doses:
        raise ValueError("NO FIELD DATA")
    return dict(trials=details,n=len(doses),mean_g=statistics.mean(doses),mae_g=statistics.mean(errors),
                max_abs_g=max(errors),sample_sd_g=statistics.stdev(doses) if len(doses)>1 else None,
                within_2g=sum(e<=2+1e-9 for e in errors)/len(errors),action_success=statistics.mean(actions))


def check_files():
    for line in (HERE/"SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest,name=line.split("  ",1)
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:
            raise ValueError("hash mismatch "+name)
    print("ACT01 archive files verified. OFFLINE ONLY")


def folder():
    f=Path("runs")/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    f.mkdir(parents=True)
    return f


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class VirtualBench:
    """One command window. Virtual clock feeds the same 40 ms heartbeat cadence."""
    def __init__(self, log):
        self.log=log
        self.fault=""
        self.on=self.used=False
        self.lease=self.end=0
        self.seq=self.pulse=0

    def record(self,event,**kw):
        self.log.write(json.dumps(dict(timestamp=stamp(),profile="SIM",event=event,
                                       powered=self.on,pulse_us=self.pulse,fault=self.fault,**kw))+"\n")
        self.log.flush()

    def stop(self,reason="STOP"):
        self.on=False
        self.pulse=0
        self.record(reason)

    def check(self,t):
        if self.on and t>=min(self.end,self.lease):
            if self.lease<self.end:
                self.fault="HEARTBEAT_TIMEOUT"
            self.stop(self.fault or "DEADLINE")

    def trial(self,us,ms,ask=input,clock=time.monotonic,cancel=lambda:False,wait=None):
        if self.fault or self.used or not 1300<=us<=1700 or not 60<=ms<=300 or ms%20:
            raise ValueError("locked or outside 1300..1700 us, 60..300 ms (20 ms steps)")
        self.used=True
        nonce=secrets.randbelow(900000)+100000
        self.record("tx",line=f"pwm arm {us} {ms}")
        self.record("challenge",token=nonce,requested_us=us,duration_ms=ms)
        start=clock()
        try:
            answer=ask(f"SIM only | type GO {nonce} within 15 s, or STOP > ")
            if cancel() or answer!=f"GO {nonce}" or clock()-start>=15:
                self.record("DENIED")
                return False
            self.record("tx",line=f"pwm GO {nonce}")
            self.on=True
            self.pulse=us
            self.end,self.lease=ms,130
            self.record("enabled",duty=(us*16384+10000)//20000)
            began=clock()
            for t in range(10,ms+1,10):
                if wait:
                    wait(.01)
                    t=max(t,int((clock()-began)*1000))
                if cancel():
                    self.fault="USER_STOP"
                    return False
                self.check(t)
                if t>=ms:
                    break
                if not self.on:
                    return False
                if self.lease-t>90:
                    continue
                self.seq+=1
                self.lease=t+130
                self.record("beat",ms=t,seq=self.seq,line=f"pwm beat {nonce} {self.seq}")
            self.check(ms)
            return not self.fault
        finally:
            self.stop()
            self.record("tx",hex=Session.stop().hex())


def trial(args):
    f=folder()
    with (f/"raw.jsonl").open("x",encoding="utf8") as log:
        sim=VirtualBench(log)
        marker=f/"sim.pending"
        marker.write_text("SIM",encoding="ascii")
        try:
            ok=sim.trial(args.us,args.ms,cancel=(f/"sim.stop").exists,wait=time.sleep)
        finally:
            marker.rename(f/"sim.finished")
        row=dict(trial_id=f.name,timestamp=stamp(),profile="SIM",pulse_us=args.us,
                 duration_ms=args.ms,fault=sim.fault or ("" if ok else "DENIED"),stop_mode="SIM_OFF")
        if ok and args.observe:
            for k in TRIAL[5:8]+TRIAL[9:13]+TRIAL[14:]:
                v=input("SIM "+k+" (blank unknown) > ").strip()
                row[k]="'"+v if v.startswith(("=","@","+","-")) else v
        sim.record("notes",row=row)
        save_csv(f/"trial.csv",[row],TRIAL)
    print(f,"SIM OFF", "completed" if ok else "denied")


def analyze(path):
    # One completed diagnostic frame, never infer the time of a physical edge.
    for line in path.read_text(encoding="utf-8",errors="replace").splitlines():
        if "@R2 ACT01-GPIO-DIAG " not in line or not line.endswith(" #") or " class=" not in line:
            continue
        d=dict(p.split("=",1) for p in line.split() if "=" in p)
        n=int(d["pairs"])
        if not 1<=n<=4 or d["mhz"]!="240" or d["samples"]!="5":
            raise ValueError("incomplete")
        pairs=[]
        for i in range(n):
            a,v,w,b=map(int,d["p"+str(i)].split(","))
            pairs.append(dict(start=a,end=b,cycles=(b-a)&0xffffffff,input=(v>>1)&1,latch=(w>>1)&1))
        return dict(classification=d["class"],fault=d["fault"],path=d["path"],pairs=pairs,release=False)
    raise ValueError("SHUTDOWN_UNCONFIRMED")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="command")
    for cmd in ("status","stop","verify","templates"):
        commands.add_parser(cmd)
    for cmd in ("stats","diagnostic"):
        commands.add_parser(cmd).add_argument("file",type=Path)
    p=commands.add_parser("replay")
    p.add_argument("profile",choices=["GPIO-DIAG","PWM-HOLD"])
    p.add_argument("file",type=Path)
    p=commands.add_parser("trial")
    p.add_argument("--us",type=int,required=True)
    p.add_argument("--ms",type=int,required=True)
    p.add_argument("--observe",action="store_true")
    p=commands.add_parser("demo")
    p.add_argument("--case",choices=SCENARIOS,default="normal")
    p.add_argument("--source",choices=["MANUAL","REMOTE","SCHEDULE","AUTO"],default="AUTO")
    p.add_argument("--target",type=float,default=20)
    args=parser.parse_args()
    if args.command=="verify":
        check_files()
    elif args.command=="templates":
        templates(folder())
    elif args.command=="trial":
        trial(args)
    elif args.command=="demo":
        if not 5<=args.target<=50:
            raise ValueError("target out of range")
        rows=simulate(args.case,args.source,args.target)
        f=folder()
        save_csv(f/"timeline.csv",rows)
        (f/"events.jsonl").write_text("".join(json.dumps(x)+"\n" for x in rows),encoding="utf8")
        print(f,json.dumps(rows[-1]))
    elif args.command=="replay":
        session=Session(args.profile)
        with args.file.open(encoding="utf8",errors="replace") as f:
            for line in f:
                if session.head in line:
                    print(json.dumps(session.decode(line[line.index(session.head):].strip())))
        if not session.latest:
            raise ValueError("no matching status")
    elif args.command=="stats":
        print(json.dumps(statistics_report(args.file),indent=2))
    elif args.command=="diagnostic":
        print(json.dumps(analyze(args.file),indent=2))
    elif args.command=="stop":
        n=0
        for marker in Path("runs").glob("*/sim.pending"):
            marker.with_name("sim.stop").touch()
            n+=1
        print("SIM STOP requested:",n,"No physical connection. This cannot stop the PCB.")
    else:
        print("SIM OFF | B1 HOLD | B2 BLOCKED | GPIO-DIAG sealed | 50 Hz 14 bit | no COM access")
        print(json.dumps(asdict(Calibration()),indent=2))


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,EOFError,KeyboardInterrupt) as e:
        sys.exit("SIM OFF / "+str(e))
