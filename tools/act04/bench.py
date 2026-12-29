"""ACT04 supervised servo bench. Default is offline verify."""
import csv,argparse,sys,os,json,time,secrets,hashlib,subprocess
from pathlib import Path
from datetime import datetime
from board import APP,PROFILE,BOARD,identity,require,ROOT,deploy,digest

MASK=2**32-1
def verify():
    sums={}
    for row in (ROOT/"SHA256SUMS").read_text().splitlines():
        h,n=row.split("  ",1)
        require(n not in sums and Path(n).name==n and digest(ROOT/n)==h,"invalid "+n)
        sums[n]=h
    require(set(sums)==set("app.bin manifest.json board.py bench.py README.md test.py example.log".split())
            and sums["app.bin"]==APP,"file list/image")
    m=json.loads((ROOT/"manifest.json").read_text())
    require(m["profile"]==PROFILE and m["app"]==APP and m["released"] is False and PROFILE==3,"wrong profile")
    return m

def delta(x,y):
    require(0<=x<=MASK and 0<=y<=MASK and ((x-y)&MASK)<2**31,"counter rollback")
    return (x-y)&MASK

def parse(line):
    require(line.startswith(b"@B ") and line.endswith(b" #") and len(line)<2400,"partial reply")
    _,event,*parts=line[:-2].decode("ascii").split()
    d={"frame":event}
    for pair in parts:
        k,v=pair.split("=")
        require(k not in d,"duplicate")
        d[k]=v if k in ("rail","event","low") else list(map(int,v.split(","))) if "," in v else int(v)
    require(d.get("rev")==400 and d["profile"]==PROFILE and d["boot"]>0 and d["rail"]=="UNKNOWN" and not d["next"] and d["review"],"wrong image")
    require(all(len(d[k])==5 for k in ("base","total","delta")) and
            d["delta"]==[delta(x,y) for x,y in zip(d["total"],d["base"])],"counter mismatch")
    require(0<=d["count"]<=40 and 0<=d["pairs"]<=4,"bounds")
    require(all(d[k] in (0,1) for k in ("hard","eligible","en","out","pad","fault","cfg","release","complete","confirmed","used","pass","routed","post","overflow","review","restored")),"nonbinary flag")
    return d

def analyze(d):
    require(d["complete"] and d["n"]==5 and len(d["ticks"])==5 and
            all(a<b for a,b in zip(d["ticks"],d["ticks"][1:])),"missing tick")
    require({k for k in d if k.startswith("e") and k[1:].isdigit()}=={"e"+str(i) for i in range(d["count"])},"extra edge")
    edges=[d["e"+str(i)] for i in range(d["count"])]
    rises=[x for v,x in edges if v==1]
    falls=[x for v,x in edges if v==0]
    order=all(bit==1-i%2 for i,(bit,x) in enumerate(edges))
    widths=[((b-a)&MASK)/80 for a,b in zip(rises,falls)] if order and d["hz"]==80000000 else []
    periods=[((b-a)&MASK)/80 for a,b in zip(rises,rises[1:])] if d["hz"]==80000000 else []
    expected=5
    short=[d["p"+str(i)] for i in range(d["pairs"])]
    require(all(0<=x<=MASK for row in edges+short for x in row),"unsigned capture")
    require(len(short)<=4 and all(delta(short[j][0],short[j-1][3])<2400000 for j in range(1,len(short))),"invalid CCOUNT")
    transient=(d["fault"]==1 and d["pass"]==0 and d["event"]=="TRANSIENT_READBACK_HIGH"
        and d["low"]=="LOW_AFTER_REWRITE" and d["inbits"]==d["rewrites"]==d["before"]==1)
    clean=(d["pass"]==1 and not d["fault"] and d["event"]==d["low"]=="CLEAN_LOW"
        and d["inbits"]==d["rewrites"]==d["before"]==0)
    ok=((transient or clean) and d["eligible"] and not d["hard"] and d["reset"] in (1,11)
        and len(short)==4 and all(not ((i|o)&2) and 0<delta(b,a)<2400000 for a,i,o,b in short)
        and not any(d[k] for k in ("en","out","pad","bad","late","extra_latch","untracked","outbits","routed"))
        and d["cfg"] and d["restored"] and d["confirmed"] and d["why"]==1 and d["phase"]==4
        and not any(d["delta"][1:]) and d["ms"]==100 and d["ticks"][0]==d["end"] and d["seq"]>0
        and d["start"]>0 and 60000<=d["pwm"]-d["start"]<71000)
    if ok:
        ok &= d["falls"]==5 and d["fenced"]==1 and 93000<=d["fence_us"]-d["pwm"]<100000
        ok &= 100000<=d["end"]-d["pwm"]<=111000 and d["end"]-d["start"]<=185000
        ok &= d["start"]<d["pwm"]<d["end"] and 1480<=d["us"]<=1520
        ok &= (len(widths)==len(rises)==len(falls)==5 and len(periods)==4 and
               all(abs(w-d["us"])<=3 for w in widths) and all(abs(p-20000)<=10 for p in periods)
               and d["pre"]==d["post"]==d["intact"]==1 and not d["overflow"] and 120000<=d["elapsed"]<=500000)
    return dict(rises=len(rises),falls=len(falls),missing_edges=max(0,2*expected-len(edges)),
        extra_edges=max(0,len(edges)-2*expected),ordered=order,width_us=widths,period_us=periods,
        first_us=widths[0] if widths else None,last_us=widths[-1] if widths else None,
        timeout=d["elapsed"]>500000 or d["why"]==4,overflow=d["overflow"],after=d["post"],
        command_us=d["us"],software_us=d["end"]-(d["pwm"] or d["start"]),
        event=d["event"],digital_samples_ok=bool(ok and clean),reviewable=bool(ok),
        power_command_us=d["end"]-d["start"],exposure_us=d["fence_us"]-d["pwm"] if d["fenced"] else None,
        pad_span_us=delta(falls[-1],rises[0])/80 if order and falls and d["hz"]==80000000 else None,
        rail="UNKNOWN",motion_observed=None)

def accept(prev,d):
    if prev:
        require(d["boot"]==prev["boot"] and d["reset"]==prev["reset"] and d["time"]>=prev["time"],"RESET")
        for x,y in zip(d["total"],prev["total"]):delta(x,y)
        if d["frame"]=="reviewed":
            require(d["reviews"]==prev["reviews"]+1 and prev["eligible"] and not d["sid"],"bad review")
            return
        if prev["sid"]:
            require(d["sid"]==prev["sid"] and d["token"]==prev["token"] and d["base"]==prev["base"],"session changed")
        require(not prev["fault"] or d["fault"],"lost latch")

def report(path):
    data=path.read_bytes()
    require(len(data)<200000 and data.endswith(b"\n"),"incomplete")
    rows=[]
    for line in data.splitlines():
        if b"@B" in line:
            d=parse(line)
            accept(rows[-1] if rows else None,d)
            rows.append(d)
    require(rows,"no reply")
    events=[d["frame"] for d in rows]
    out=dict(events=events,exchange=False,last=rows[-1])
    if "result" in events:
        r=rows[events.index("result")]
        out.update(analyze(r))
        a=rows[-1]
        out["exchange"]=(events==["status","challenge","enabled","result","stop"] and
          all(x["release"]==1 and x["reviews"]==r["reviews"] for x in rows) and rows[0]["phase"]==0 and not rows[0]["used"] and rows[1]["phase"]==1 and rows[1]["token"] and
          rows[2]["phase"]==(3 if PROFILE==2 else 2) and rows[2]["en"]==rows[2]["out"]==int(PROFILE!=1) and
          all(x["cfg"] and not x["fault"] for x in rows[:3]) and all(x["us"]==r["us"] and x["ms"]==r["ms"] for x in rows[1:]) and
          a["complete"] and not any(a["delta"][1:]) and not a["en"] and not a["out"] and
          all(r[k]==a[k] for k in r if k not in ("frame","total","delta","time","stack")))
    return out

class Link:
    def __init__(self,p,folder):
        self.p=p
        self.path=folder/"rx.log"
        self.path.touch(exist_ok=False)
        self.trace=folder/"io.jsonl"
        self.prev=None
        self.go="NOT_SENT"
        self.buffer=b""
        self.sent=0
    def log(self,**data):
        with self.trace.open("a") as f: print(json.dumps(dict(ns=time.monotonic_ns(),**data)),file=f)
    def send(self,b):
        self.log(attempt=b.hex() if not b.startswith(b"D permit ") else "PERMIT_REDACTED")
        n=self.p.write(b)
        self.log(written=n)
        require(n==len(b),"ambiguous write")
    def wait(self,event):
        end=time.monotonic()+1.4
        while time.monotonic()<end:
            if b"\n" not in self.buffer:
                chunk=self.p.read(512)
                if chunk:
                    with self.path.open("ab") as f:f.write(chunk)
                    self.buffer+=chunk
                    require(len(self.buffer)<8192,"bad stream")
            while b"\n" in self.buffer:
                line,self.buffer=self.buffer.split(b"\n",1)
                if b"@B" not in line:continue
                d=parse(line)
                accept(self.prev,d)
                self.prev=d
                require(d["frame"]==event,"unexpected "+d["frame"])
                return d
            if event=="result" and self.sent<3 and time.monotonic()-self.start>=self.sent*.04 and time.monotonic()-self.start<self.beat_until:
                self.sent+=1
                self.send(f'D beat {self.prev["token"]} {self.sent}\n'.encode())
        raise TimeoutError("missing "+event)
    def run(self,action,marker,us=1500,ask=None):
        if ask is None:ask=input
        if action=="stop":
            self.send(b"\x03")
            return self.wait("stop")
        self.send(b"B status\n")
        d=self.wait("status")
        if action=="status":return d
        if hasattr(self,"before"):accept(self.before,d)
        require((PROFILE==2 and us==1000) or (PROFILE==3 and 1480<=us<=1520),"wrong request")
        require(d["phase"]==0 and d["release"]==d["cfg"]==1 and not any(d[k] for k in
                ("fault","en","out","pad","used","sid","routed","token","complete")) and not any(d["total"][1:]),"not ready")
        sid=secrets.randbelow(MASK)+1
        with marker.open("x") as used:
            print(APP,d["boot"],sid,self.path.parent.name,file=used)
            used.flush()
            os.fsync(used.fileno())
        stop=True
        try:
            begin=time.monotonic()
            self.send(f'D arm {sid} {PROFILE} {us} {d["boot"]}\n'.encode())
            c=self.wait("challenge")
            token=c["token"]
            require(token and c["sid"]==sid and c["phase"]==1 and c["cfg"] and not c["fault"] and not c["en"]
                and not c["out"] and not c["pad"] and c["us"]==(0 if PROFILE==2 else us) and
                c["ms"]==(1000 if PROFILE==2 else 100) and not any(c["total"][1:]),"challenge refused")
            text=f"GO {token}"
            require(ask("Type "+text+" > ")==text and time.monotonic()-begin<14 and
                not self.p.in_waiting and not self.buffer.strip(),"cancelled/expired")
            self.go="UNKNOWN"
            self.start=time.monotonic()
            self.beat_until=.110
            self.send(f"D GO {token} {sid}\n".encode())
            e=self.wait("enabled")
            require(e["phase"]==(3 if PROFILE==2 else 2) and e["cfg"] and not e["fault"] and
                    e["en"]==e["out"]==int(PROFILE!=1) and not any(e["delta"][1:]),"enable mismatch")
            self.go="ACK"

            r=self.wait("result")
            self.received=time.monotonic()
            self.result=r
            stop=False
            self.send(b"\x03")
            self.wait("stop")
            out=report(self.path)
            out["exchange"] &= bool(r["seq"]==self.sent and self.sent and not self.buffer.strip())
            return out
        finally:
            if stop:self.p.write(b"\x03")

def save(path,obj):
    with path.open("x",encoding="utf-8") as f:
        json.dump(obj,f,indent=2)
        f.flush()
        os.fsync(f.fileno())

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def confirm(text):
    require(input("Type "+text+" > ")==text,"cancelled")

def ready(d):
    require(d["reset"] in (1,11) and d["phase"]==0 and d["cfg"] and not any(d["total"][1:]) and
            not any(d[k] for k in ("en","out","pad","used","fault","hard","sid","token","routed","complete")),
            "preflight failed, leave B out")

def observation(out):
    import math
    def choice(prompt,options):
        v=input(prompt+" "+options+" > ").strip().upper()
        return v if v in options.split("/") else "UNKNOWN"
    def number(prompt):
        value=input(prompt+" (blank if unknown) > ").strip()
        if not value:return None
        try:x=float(value)
        except ValueError:return None
        return x if math.isfinite(x) else None
    return dict(removal=choice("B removed","NORMAL/EMERGENCY"),
        motion=choice("Motion","YES/NO/UNKNOWN"),direction=choice("Facing shaft","CW/CCW/NONE/UNKNOWN"),
        stopped=choice("Stopped without emergency cut","YES/NO/UNKNOWN"),
        motion_ms=number("Actual observed motion ms"),rail=choice("External U4.2 observation","NORMAL/ABNORMAL/UNKNOWN"),
        min_v=number("Running min V"),peak_v=number("Peak V including transitions"),
        off_v=number("V after shutdown BEFORE unplugging B"),source=input("External record ID > ").strip(),
        notes=input("Notes > "),us=out["command_us"],fault=out["last"]["fault"])

def classify(row):
    if row["rail"]=="ABNORMAL" or (row["peak_v"] is not None and row["peak_v"]>5.5):
        return "RAIL_FAULT"
    if ((row["min_v"] is not None and row["min_v"]<4.8) or
        (row["off_v"] is not None and abs(row["off_v"])>.1)):return "RAIL_FAULT"
    if row["removal"]!="NORMAL" or row["stopped"]=="NO":return "STOP_FAULT"
    if not (row["rail"]=="NORMAL" and row["source"] and row["stopped"]=="YES"
            and all(row[k] is not None for k in ("min_v","peak_v","off_v"))
            and 4.8<=row["min_v"]<=row["peak_v"]<=5.5 and abs(row["off_v"])<=.1):
        return "EVIDENCE_INCOMPLETE"
    if row["motion"]=="NO" and row["direction"]=="NONE":return "NEUTRAL_CANDIDATE"
    if row["motion"]=="YES" and row["direction"] in ("CW","CCW"):return row["direction"]
    return "EVIDENCE_INCOMPLETE"

def calibration(history):
    groups={v:sorted(int(k) for k,x in history.items() if x==v)
            for v in ("CW","CCW","NEUTRAL_CANDIDATE")}
    cw,ccw,quiet=groups.values()
    if cw and ccw:
        require(max(cw)<min(ccw) or max(ccw)<min(cw),"inconsistent directions")
        lo,hi=(cw,ccw) if cw[0]<ccw[0] else (ccw,cw)
        require(all(max(lo)<q<min(hi) for q in quiet),"inconsistent neutral observations")
    return dict(observed_us=groups,bracketed=bool(cw and ccw and quiet),automatic_use=False)

def export(folder,out):
    save(folder/"summary.json",out)
    with (folder/"capture.csv").open("x",newline="") as f:
        w=csv.writer(f)
        w.writerow(["pulse","command_us","width_us","period_since_previous_us","pad_span_us","exposure_us","power_command_us"])
        for i,v in enumerate(out["width_us"]):
            w.writerow([i+1,out["command_us"],v,out["period_us"][i-1] if i else "",
                        out["pad_span_us"],out["exposure_us"],out["power_command_us"]])

def review(link,d,state,folder,marker):
    require(d["release"] and d["eligible"] and d["phase"]==4 and not d["hard"],"digital HOLD")
    app,boot,sid,name=marker.read_text().split()
    require((app,int(boot),int(sid))==(APP,d["boot"],d["sid"]) and Path(name).name==name,"missing session")
    old=ROOT/"logs"/name
    out=report(old/"rx.log")
    a=out["last"]
    require(out==read(old/"summary.json") and out["exchange"] and out["reviewable"]
            and not (old/"failure.json").exists() and all(a[k]==d[k] for k in a if k not in
                ("frame","total","delta","time","stack")) and not any(d["delta"][1:]),"evidence mismatch")
    row=read(old/"observed.json")
    result=classify(row)
    print(json.dumps(row),result,d["event"],"fault",d["fault"])
    require(result in ("NEUTRAL_CANDIDATE","CW","CCW") and row["us"]==d["us"] and row["fault"]==d["fault"],result)
    history={}
    for i in range(d["reviews"]):
        rec=read(state/f"{i}.review")
        history[rec["us"]]=rec["observed"]
    require(history.setdefault(str(d["us"]),result)==result,"conflicting observation")
    points=calibration(history)
    confirm(f"REVIEW {sid} B-OUT STOPPED RAIL-OK")
    link.send(f'D review {boot} {sid} {d["token"]}\n'.encode())
    r=link.wait("reviewed")
    ready(r)
    require(r["anomalies"]==d["anomalies"]+d["fault"] and r["release"],"history lost")
    record=dict(boot=boot,sid=sid,us=str(d["us"]),observed=result,fault=d["fault"],
                raw=digest(old/"rx.log"),observation=digest(old/"observed.json"))
    save(state/f'{d["reviews"]}.review',record)
    save(folder/"observed_map.json",history)
    save(folder/"calibration.json",points)
    print("Observed pulses only",history,"No movement authorized.")
    return r

def motion(p,folder,state,action,us,ticket):
    pre=folder/"preflight"
    pre.mkdir()
    check=Link(p,pre)
    d=check.run("status",None)
    ready(d)
    require(ticket["app"]==APP and ticket["boot"]==d["boot"],"approval does not match boot")
    n=d["reviews"]
    marker=state/f"{n}.used"
    require(not marker.exists() and len(list(state.glob("*.used")))==n and
            all((state/f"{i}.review").exists() for i in range(n)),"session already used or history missing")
    require(action=="neutral" or n>0,"first trial must be neutral")
    if not d["release"]:
        require(n==0,"reset")
        raw=bytes.fromhex(ticket["permit"])
        require(40<=len(raw)<=104,"invalid permit")
        check.send(b"D permit "+raw.hex().encode()+b"\n")
        d=check.wait("permitted")
        ready(d)
    require(d["release"] and not check.buffer.strip() and not p.in_waiting,"HOLD")
    link=Link(p,folder)
    link.before=d
    print("Unloaded only. Any anomaly: pull B immediately. Ctrl+C requests STOP. Watch for motion even at 1500 us.")
    try:
        print("Connect B now. Verify U4.2 reads zero, LED3 dark. Abnormal: pull B.")
        confirm("ZERO LED-DARK")
        out=link.run(action,marker,us)
        if out["exchange"] and out["reviewable"]:
            print("Check independent rail decay and stop now. Pull B immediately if abnormal.",flush=True)
            time.sleep(max(0,link.received+5-time.monotonic()))
    finally:
        print("UNPLUG B NOW. No automatic retry.",flush=True)
    export(folder,out)
    row=observation(out)
    save(folder/"observed.json",row)
    print(out["event"],"fault",out["last"]["fault"],classify(row),"HOLD pending review")
    require(out["exchange"] and out["reviewable"],"digital HOLD")
    return out

def run(action,us=1500):
    verify()
    move=action in ("neutral","jog")
    if move:
        require(us==1500 if action=="neutral" else 1480<=us<=1520 and us!=1500,"invalid pulse")
        require((ROOT/"permit.json").is_file(),"HOLD: no electrical approval, leave B disconnected")
        ticket=read(ROOT/"permit.json")
    require(sys.platform=="win32" and sys.stdin.isatty(),"interactive Windows only")
    import serial
    from importlib.metadata import version
    state=Path(os.environ["LOCALAPPDATA"])/"PetFeeder"/"ACT04"
    state.mkdir(parents=True,exist_ok=True)
    receipt=state/"installed.sha256"
    if action!="stop":
        confirm("B-OUT UNLOADED" if move or action=="review" else "B-OUT")
    identity(BOARD)
    folder=ROOT/"logs"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(folder,flush=True)
    try:
        if action=="flash":
            require(not receipt.exists() and not list(state.glob("*.used")),"already installed or attempted")
            confirm("SERVO-OUT RESET ACT03 FLASH ACT04")
            major=int(version("esptool").split(".")[0])
            require(major in (4,5),"esptool")
            (state/"FLASH.reserved").touch(exist_ok=False)
            deploy(major,folder,BOARD,identity,subprocess.run)
            receipt.write_text(APP)
            print("App installed. Keep B out. Motion locked.")
            return
        if action!="stop":require(receipt.read_text()==APP,"installation receipt")
        with serial.Serial(None,115200,timeout=.005,write_timeout=.04) as p:
            p.dtr=False
            p.rts=False
            p.port="COM17"
            p.open()
            if move:return motion(p,folder,state,action,us,ticket)
            link=Link(p,folder)
            d=link.run("stop" if action=="stop" else "status",None)
            if action=="review":d=review(link,d,state,folder,state/f'{d["reviews"]}.used')
            save(folder/"summary.json",d)
            print(json.dumps(d,indent=2))
            return d
    except BaseException as exc:
        save(folder/"failure.json",dict(error=str(exc),retry=False))
        raise

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",nargs="?",default="verify",choices=["verify","report","flash","status","stop","neutral","jog","review"])
    parser.add_argument("arg",nargs="?")
    a=parser.parse_args()
    if a.action=="report":print(json.dumps(report(Path(a.arg)),indent=2))
    elif a.action=="verify":print(verify())
    else:
        require(a.arg is None or a.action=="jog","unexpected parameter")
        if a.action=="jog" and a.arg is None:
            require((ROOT/"permit.json").is_file(),"HOLD: no permit")
            a.arg=input("Single pulse width in us (1480..1520 except 1500) > ")
        run(a.action,int(a.arg) if a.arg else 1500)
