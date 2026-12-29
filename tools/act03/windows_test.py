"""Full client rehearsal with a synthetic COM object, no pySerial or physical USB."""
from pathlib import Path
import os,sys,tempfile,zipfile,io,contextlib,json
from unittest.mock import patch
from types import SimpleNamespace
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile('dist/windows_flash/PetFeeder-ACT03-B1.zip') as z:z.extractall(tmp)
    sys.path.insert(0,tmp)
    import bench as b
    class Fake:
        in_waiting=0
        def __init__(self):
            self.sent=[];self.q=b""
            self.lines=[x+b'\n' for x in (b.ROOT/'example.log').read_bytes().splitlines() if x]
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def open(self):assert not self.dtr and not self.rts and self.port=="COM17"
        def write(self,x):
            self.sent.append(x)
            if x==b'B status\n':
                self.q=self.lines[0]
                if case=="reset" and len(self.sent)==2:self.q=self.q.replace(b"boot=77",b"boot=78")
            elif x==b'D arm 42 2 1000 77\n':self.q=self.lines[1]
            elif x==b'D GO 77 42\n':self.q=self.lines[2]
            elif x.startswith(b'D beat '):
                if x.endswith(b' 24\n'):self.q=self.lines[3]
            elif x==b'\x03':self.q=self.lines[4]
            else:raise AssertionError(x)
            return len(x)
        def read(self,n):
            take,self.q=self.q[:n],self.q[n:]
            if not take:b.time.sleep(.002)
            return take
    for case in ["nonzero","reset","cancel","cut","normal"]:
        fake=Fake()
        base=Path(tmp)/case
        state=base/"PetFeeder"/"ACT03-B1"
        state.mkdir(parents=True)
        (state/"installed.sha256").write_text(b.APP)
        answers=iter(["B-OUT SERVO-OUT","0.6" if case=="nonzero" else "0.00","U4 ZERO","NO" if case=="cancel" else "GO 77","CUT" if case=="cut" else ""])
        with patch.object(sys,"platform","win32"),patch.object(sys.stdin,"isatty",return_value=True),patch.dict(sys.modules,{"serial":SimpleNamespace(Serial=lambda *a,**k:fake)}),patch.dict(os.environ,LOCALAPPDATA=str(base)),patch.object(b,"identity",lambda x:None),patch.object(b.secrets,"randbelow",return_value=41),patch("builtins.input",side_effect=lambda x:next(answers)),contextlib.redirect_stdout(io.StringIO()):
            try:b.run("power-test",1500)
            except ValueError:assert case!="normal"
            else:assert case=="normal"
        assert fake.sent.count(b'D GO 77 42\n')==int(case in ("normal","cut"))
        assert (state/"TRIAL.used").exists()==(case not in ("nonzero","reset"))
        print("PASS",case)
