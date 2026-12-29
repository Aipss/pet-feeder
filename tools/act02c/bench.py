"""ACT02C. Defaults to offline verification. COM17 only for the released profile."""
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
    require(set(sums)==set("app.bin manifest.json board.py bench.py README.md trial.csv test.py example.log".split())
            and sums["app.bin"]==APP,"file list/image")
    m=json.loads((ROOT/"manifest.json").read_text())
    require(m["profile"]==PROFILE and m["app"]==APP and m["released"]==(PROFILE==1),"wrong profile")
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
    require(d.get("rev")==203 and d["profile"]==PROFILE and d["boot"]>0 and d["rail"]=="UNKNOWN" and not d["next"] and d["review"],"wrong image")
    require(all(len(d[k])==5 for k in ("base","total","delta")) and
            d["delta"]==[delta(x,y) for x,y in zip(d["total"],d["base"])],"counter mismatch")
    require(0<=d["count"]<=40 and 0<=d["pairs"]<=4,"bounds")
    require(all(d[k] in (0,1) for k in ("en","out","pad","fault","cfg","release","complete","confirmed","used","pass","routed","post","overflow","review","restored")),"nonbinary flag")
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
    expected=0 if PROFILE==2 else 5
    short=[d["p"+str(i)] for i in range(d["pairs"])]
    require(all(0<=x<=MASK for row in edges+short for x in row),"unsigned capture")
    require(len(short)<=4 and all(delta(short[j][0],short[j-1][3])<2400000 for j in range(1,len(short))),"invalid CCOUNT")
    clean=(len(short)==4 and all(not ((i|o)&2) and 0<delta(b,a)<2400000 for a,i,o,b in short)
           and not any(d[k] for k in ("fault","en","out","pad","bad","late","extra_latch","untracked","inbits","outbits","rewrites","before"))
           and d["cfg"] and d["restored"] and d["confirmed"] and d["event"]==d["low"]=="CLEAN_LOW")
    ok=clean and d["pass"] and d["why"]==1 and d["phase"]==4 and not any(d["delta"][1:])
    ok &= d["ms"]==(500 if PROFILE==2 else 100) and d["ticks"][0]==d["end"] and d["seq"]>0 and d["end"]>d["start"]>0
    if expected:
        ok &= d["falls"]==5 and d["fenced"]==1 and 93000<=d["fence_us"]-d["pwm"]<100000
        ok &= 100000<=d["end"]-d["pwm"]<=111000 and (PROFILE!=1 or d["us"]==1500)
        ok &= d["start"]<d["pwm"]<d["end"] and 1480<=d["us"]<=1520
        ok &= (len(widths)==len(rises)==len(falls)==5 and len(periods)==4 and
               all(abs(w-d["us"])<=3 for w in widths) and all(abs(p-20000)<=10 for p in periods)
               and d["pre"]==d["post"]==d["intact"]==1 and not d["overflow"] and 120000<=d["elapsed"]<=500000)
    return dict(rises=len(rises),falls=len(falls),missing_edges=max(0,2*expected-len(edges)),
        extra_edges=max(0,len(edges)-2*expected),ordered=order,width_us=widths,period_us=periods,
        first_us=widths[0] if widths else None,last_us=widths[-1] if widths else None,
        timeout=d["elapsed"]>500000 or d["why"]==4,overflow=d["overflow"],after=d["post"],
        command_us=d["us"],software_us=d["end"]-(d["pwm"] or d["start"]),
        event=d["event"],digital_samples_ok=bool(ok),rail="UNKNOWN",motion_observed=None)

def accept(prev,d):
    if prev:
        require(d["boot"]==prev["boot"] and d["reset"]==prev["reset"] and d["time"]>=prev["time"],"RESET")
        for x,y in zip(d["total"],prev["total"]):delta(x,y)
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
          rows[0]["phase"]==0 and not rows[0]["used"] and rows[1]["phase"]==1 and rows[1]["token"] and
          rows[2]["phase"]==(3 if PROFILE==2 else 2) and rows[2]["en"]==rows[2]["out"]==int(PROFILE!=1) and
          all(x["cfg"] and not x["fault"] for x in rows[:3]) and all(x["us"]==r["us"] and x["ms"]==r["ms"] for x in rows[1:]) and
          a["complete"] and not any(a["delta"][1:]) and not a["en"] and not a["out"] and
          all(r[k]==a[k] for k in r if k not in ("frame","total","delta","time")))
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
        self.log(attempt=b.hex())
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
            if event=="result" and time.monotonic()-self.start>=self.sent*.04 and time.monotonic()-self.start<self.beat_until:
                self.sent+=1
                self.send(f'C beat {self.prev["token"]} {self.sent}\n'.encode())
        raise TimeoutError("missing "+event)
    def run(self,action,marker,us=1500,ask=input):
        if action=="stop":
            self.send(b"\x03")
            return self.wait("stop")
        self.send(b"B status\n")
        d=self.wait("status")
        if action=="status":return d
        require(d["phase"]==0 and d["release"]==d["cfg"]==1 and not any(d[k] for k in
                ("fault","en","out","pad","used","sid","routed","token","complete")) and not any(d["total"][1:]),"not ready")
        sid=secrets.randbelow(MASK)+1
        marker.touch(exist_ok=False)
        stop=True
        try:
            begin=time.monotonic()
            self.send(f"C arm {sid} {PROFILE} {us}\n".encode())
            c=self.wait("challenge")
            token=c["token"]
            require(token and c["sid"]==sid and c["phase"]==1 and c["cfg"] and not c["fault"] and not c["en"]
                and not c["out"] and not c["pad"] and c["us"]==(0 if PROFILE==2 else us) and
                c["ms"]==(500 if PROFILE==2 else 100) and not any(c["total"][1:]),"challenge refused")
            text=f"GO {token}"
            require(ask("Type "+text+" > ")==text and time.monotonic()-begin<14 and
                not self.p.in_waiting and not self.buffer.strip(),"cancelled/expired")
            self.go="UNKNOWN"
            self.start=time.monotonic()
            self.beat_until=.45 if PROFILE==2 else .125
            self.send(f"C GO {token} {sid}\n".encode())
            e=self.wait("enabled")
            require(e["phase"]==(3 if PROFILE==2 else 2) and e["cfg"] and not e["fault"] and
                    e["en"]==e["out"]==int(PROFILE!=1) and not any(e["delta"][1:]),"enable mismatch")
            self.go="ACK"
            r=self.wait("result")
            stop=False
            self.send(b"\x03")
            self.wait("stop")
            out=report(self.path)
            out["exchange"] &= bool(r["seq"]==self.sent and self.sent and not self.buffer.strip())
            return out
        finally:
            if stop:self.send(b"\x03")

def run(action,us):
    allowed={1:("pwm-test",),2:("power",),3:("neutral","jog")}
    require(verify()["released"] and action in ("flash","status","stop")+allowed[PROFILE],"REVIEW-HOLD")
    if action=="power":us=1
    if action=="neutral":require(us==1500,"candidate only")
    if action=="jog":require(1480<=us<=1520 and us!=1500,"uncalibrated jog")

    require(sys.platform=="win32" and sys.stdin.isatty(),"interactive Windows only")
    import serial
    from importlib.metadata import version
    state=Path(os.environ["LOCALAPPDATA"])/"PetFeeder"/{1:"ACT02C-PAD-R1",2:"ACT02C-B1",3:"ACT02C-SERVO"}[PROFILE]
    state.mkdir(parents=True,exist_ok=True)
    receipt=state/"installed.sha256"
    marker=state/"PAD.used"
    if action!="stop":
        require(PROFILE==1,"isolation only")
        require(input("Same board, battery B and servo unplugged. Type B-OUT SERVO-OUT > ")=="B-OUT SERVO-OUT","cancelled")
    identity(BOARD)
    folder=ROOT/"logs"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(folder,flush=True)
    if action=="flash":
        require(not marker.exists() and not receipt.exists() and input("ACT02B archived. Reset loses RAM latch. Type RESET ACT02B FLASH R1 > ")=="RESET ACT02B FLASH R1","cancelled")
        major=int(version("esptool").split(".")[0])
        require(major in (4,5),"esptool")
        (state/"FLASH.used").touch(exist_ok=False)
        deploy(major,folder,BOARD,identity,subprocess.run)
        receipt.write_text(APP)
        print("App only. No PWM. Wait for USB, then run pwm-test separately.")
        return
    require(receipt.read_text()==APP,"installation receipt")
    if action in allowed[PROFILE]:require(not marker.exists(),"already reserved")
    link=None
    try:
        with serial.Serial(None,115200,timeout=.005,write_timeout=.04) as p:
            p.dtr=False
            p.rts=False
            p.port="COM17"
            p.open()
            link=Link(p,folder)
            out=link.run(action,marker,us)
        (folder/"summary.json").write_text(json.dumps(out,indent=2))
        print(json.dumps(out,indent=2))
        if "last" in out:
            with (folder/"capture.csv").open("x",newline="") as f:
                w=csv.writer(f)
                w.writerow(["pulse","command_us","width_us","period_since_previous_us"])
                for i,v in enumerate(out["width_us"]):
                    w.writerow([i+1,out["command_us"],v,out["period_us"][i-1] if i else ""])
        if action in allowed[PROFILE]:require(out["exchange"] and out["digital_samples_ok"],"HOLD, no retry")
    except BaseException as exc:
        (folder/"failure.json").write_text(json.dumps(dict(error=str(exc),go=link.go if link else "NOT_SENT",retry=False)))
        raise
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",nargs="?",default="verify",choices=["verify","report","flash","status","stop"]+{1:["pwm-test"],2:["power"],3:["neutral","jog"]}[PROFILE])
    parser.add_argument("arg",nargs="?")
    a=parser.parse_args()
    print(verify())
    if a.action=="report":print(json.dumps(report(Path(a.arg)),indent=2))
    elif a.action!="verify":
        require(a.arg is None or a.action=="jog","unexpected parameter")
        run(a.action,int(a.arg) if a.arg else 1500)
