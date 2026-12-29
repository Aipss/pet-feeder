"""Build the host-only controller adapter and replay, without mutating ACT01."""
import re,sys,subprocess,json,shutil,select
from pathlib import Path
t=Path("tools/act02b")
f=Path("firmware/petfeeder")
h=f/"build/act02c-feed"
h.mkdir(exist_ok=True)
old=Path("tools/actuator01/client")
s=(old/"feeding.py").read_text()
for a,b in [
 ("self.loss-self.target","max(self.loss,self.gain)-self.target"),
 ("loss-self.prev_loss<.4","gain-self.prev_gain<.4 or loss-self.prev_loss<.4"),
 ("if loss>self.target+2","if max(gain,loss)>self.target+2"),
 ("+loss>60","+max(loss,gain)>60"),("or loss>self.target+2","or max(loss,gain)>self.target+2"),
 ("abs(loss-self.target)<=2","abs(gain-self.target)<=2"),
 ("remaining=self.target-self.loss","remaining=self.target-self.gain"),
 ('schema="ACT01/1"','schema="ACT02B/1",primary="bowl",measured_us=None')]:
    assert s.count(a)==1,a
    s=s.replace(a,b)
(h/"feeding.py").write_text(s)
for n in ("flap_gate.py","simulation.py"):shutil.copyfile(old/n,h/n)
sys.path.insert(0,str(h))
from simulation import simulate,SCENARIOS,Plant
from feeding import Sample
comp=f/"components"
subprocess.run(["g++","-std=c++20","-Wall","-Werror",t/"bridge.cpp",comp/"feeding/controller.cpp",
        *["-I"+str(comp/n) for n in ("feeding","system_state","vision_core")],"-o",h/"bridge"],check=True)
runs={}
for source in ["AUTO","MANUAL","REMOTE","SCHEDULE"]:
    for case in SCENARIOS if source=="AUTO" else ["normal"]:
        a=Plant(case).sample(20)
        cmd=f'{["AUTO","MANUAL","REMOTE","SCHEDULE"].index(source)} {a.hopper} {a.bowl} {int(case!="unknown")}\n'
        with subprocess.Popen([h/"bridge"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
            try:
                proc.stdin.write(cmd)
                proc.stdin.flush()
                assert select.select([proc.stdout],[],[],3)[0]
                reply=proc.stdout.readline().strip()
                if reply=="BLOCKED":
                    assert case=="unknown"
                    rows=simulate(case,source)
                    assert rows[-1]["result"]=="REJECTED"
                    accounting=""
                else:
                    ident,job,target=reply.split()
                    rows=simulate(case,source,float(target))
                    for row in rows:
                        row.update(feeding_id=ident,dispense_id=job)
                    r=rows[-1]
                    ok=r["result"]=="COMPLETE"
                    assert ok==(case=="normal"),(case,r)
                    answer=f'{r["ms"]} {int(ok)} {int(r["gate"]=="CLOSED_CONFIRMED")} {r["bowl_gain_g"]} {r["hopper_loss_g"]}\n'
                    accounting=proc.communicate(answer,timeout=3)[0].strip()
                    assert accounting.startswith("ACCOUNT")
                assert proc.wait(timeout=2)==0
                print(source,case,rows[-1]["result"],rows[-1]["reason"],reply,accounting)
            finally:
                if proc.poll() is None:proc.kill()
        runs[source+" "+case]=rows
# Historic post-capture streams only. Never inject as live data.
for path in [*Path("logs").glob("H04-F*225210*.log"),*Path("logs/ACT02A").glob("*/rx.log")]:
    latest={};total=accepted=0
    for line in path.read_text(errors="replace").splitlines():
        m=re.search(r'weighing: DATA (hopper|bowl) (.+)',line)
        if not m:continue
        d=dict(re.findall(r'(\w+)=([-\w.]+)',m[2]))
        if "calibration_revision" not in d or "sample_time_ms" not in d:continue
        latest[m[1]]=d
        if len(latest)!=2:continue
        pair=[latest[n] for n in ("hopper","bowl")]
        stamps=[int(w["sample_time_ms"]) for w in pair]
        rev=tuple(int(w["calibration_revision"]) for w in pair)
        x=Sample(max(stamps),1798329600,True,*[float(w["weight_g"]) for w in pair],*stamps,
             all(w["weight_valid"]==w["raw_valid"]==w["calibrated"]=="1" for w in pair),
             all(w["stable"]=="1" for w in pair),rev,None)
        total+=1
        accepted+=int(not x.check() and x.stable and rev==(7,12))
    print("REPLAY",path,total,"stable aligned 7/12",accepted)
html=Path("tools/act02c/panel.html").read_text().replace("/*DATA*/",json.dumps(runs,separators=(",",":"))).replace("/*CSS*/",Path("tools/demo01/web/style.css").read_text())
Path("dist/act02c/DEMO-01-ACT02C.html").write_text(html)
