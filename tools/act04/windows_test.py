"""Exercise the extracted archive via simulated pySerial. No hardware access."""
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import tempfile,sys,zipfile,os,io,contextlib,json,time
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile("dist/windows_flash/PetFeeder-ACT04-SERVO-HOLD.zip") as z:z.extractall(tmp)
    sys.path.insert(0,tmp)
    import bench as b
    state=Path(tmp)/"PetFeeder"/"ACT04"
    state.mkdir(parents=True)
    (state/"installed.sha256").write_text(b.APP)
    b.save(b.ROOT/"permit.json",dict(app=b.APP,boot=77,permit="aa"*103))
    lines=[x+b"\n" for x in Path("logs/act04/SIM-transient.log").read_bytes().splitlines() if x]
    locked=lines[1].replace(b"release=1",b"release=0")
    class Fake:
        in_waiting=0
        q=b""
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def open(self):assert not self.dtr and not self.rts and self.port=="COM17"
        def write(self,x):
            assert not self.q
            sent.append(x)
            if x==b'B status\n':self.q=next(status)
            elif x.startswith(b'D permit '):self.q=lines[0]
            elif x==b'D review 77 42 77\n':self.q=lines[6]
            elif x.startswith(b'D arm '):self.q=lines[2+offset]
            elif x.startswith(b'D GO '):self.q=lines[3+offset]
            elif x.startswith(b'D beat '):
                if x.endswith(b' 3\n'):self.q=lines[4+offset]
            elif x==b'\x03':self.q=lines[5+offset]
            else:raise AssertionError(x)
            return len(x)
        def read(self,n):
            take,self.q=self.q[:n],self.q[n:]
            if not take:delay(.002)
            return take
    delay=time.sleep
    sent=[]
    with patch.object(sys,"platform","win32"),patch.object(sys.stdin,"isatty",return_value=True),patch.dict(
        sys.modules,{"serial":SimpleNamespace(Serial=lambda *a,**k:Fake())}),patch.dict(os.environ,LOCALAPPDATA=tmp),patch.object(
        b,"identity",lambda x:None),patch.object(b.secrets,"randbelow",side_effect=[41,42]),patch(
        "builtins.input",side_effect=lambda x:next(answers)),patch.object(b.time,"sleep",lambda _:None),contextlib.redirect_stdout(io.StringIO()):
        def trial(a,us,obs):
            global answers
            answers=iter(["B-OUT UNLOADED","ZERO LED-DARK","GO 77","NORMAL",*obs,"YES","","NORMAL","4.91","5.12","0.01","SIM",""])
            return b.run(a,us)
        offset=0
        status=iter([locked,lines[1]])
        r=trial("neutral",1500,["NO","NONE"])
        assert r["exchange"] and r["reviewable"] and not r["digital_samples_ok"] and r["last"]["fault"]
        folder=next((b.ROOT/"logs").iterdir())
        assert len((folder/"capture.csv").read_text().splitlines())==6
        row=b.read(folder/"observed.json")
        assert b.classify(row)=="NEUTRAL_CANDIDATE"
        for change,expect in [({"rail":"UNKNOWN"},"EVIDENCE_INCOMPLETE"),({"off_v":None},"EVIDENCE_INCOMPLETE"),
            ({"peak_v":7.99},"RAIL_FAULT"),({"rail":"ABNORMAL"},"RAIL_FAULT"),
            ({"stopped":"NO"},"STOP_FAULT"),({"removal":"EMERGENCY"},"STOP_FAULT"),
            ({"motion":"UNKNOWN"},"EVIDENCE_INCOMPLETE")]:
            assert b.classify(dict(row,**change))==expect
        after=lines[5].replace(b"@B stop",b"@B status")
        for first in [locked.replace(b'boot=77',b'boot=79'),after,lines[1]]:
            status=iter([first])
            try:trial("jog",1520,["YES","CW"])
            except ValueError:pass
            else:raise AssertionError("allowed before review")
        assert len([x for x in sent if x.startswith(b"D GO")])==1
        status=iter([after])
        answers=iter(["B-OUT UNLOADED","REVIEW 42 B-OUT STOPPED RAIL-OK"])
        reviewed=b.run("review")
        assert reviewed["anomalies"]==reviewed["reviews"]==1
        offset=6
        status=iter([lines[7],lines[7]])
        r=trial("jog",1520,["YES","CW"])
        assert r["exchange"] and r["digital_samples_ok"] and r["width_us"]==[1520]*5
        assert len([x for x in sent if x.startswith(b"D GO")])==2 and (state/"0.used").exists() and (state/"1.used").exists()
    print("PASS SIM first transient + retained fault, export, 7 observation faults, reset/duplicate/no-review denial, independent review and new GO 1520")
