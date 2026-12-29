"""Extracted Windows client. No device, key, or real permit."""
import sys,hashlib,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()))
import bench as b
print("SIM ONLY — temporary directory and disposable key, no real permit",flush=True)
assert b.verify()["released"] is False
assert b.APP=="18f0d567c646fb0168db831c619a0cf7696080fdc0b597b2878bb0b1cd0d1d40"
for action in ["neutral","jog"]:
    args=[sys.executable,"-B","bench.py",action]+(["1480"] if action=="jog" else [])
    p=subprocess.run(args,capture_output=True,timeout=5)
    assert p.returncode and b"MISSING_PERMIT" in p.stdout and b"Traceback" not in p.stderr
for code in "12345678":
    answers=[code,"NORMAL","YES","","",""]
    with patch("builtins.input",side_effect=answers):
        row=b.observation(dict(command_us=1500,last=dict(fault=0)))
    assert row["event"]==code and row["peak_v"] is None
    assert b.classify(row)=={"5":"STOP_FAULT","6":"RESET","7":"RAIL_FAULT"}.get(code,"EVIDENCE_INCOMPLETE")
    if code in "123":
        row.update(rail="NORMAL",min_v=4.9,peak_v=5.1,off_v=.02,source="SIM")
        assert b.classify(row)=={"1":"NEUTRAL_CANDIDATE","2":"CW","3":"CCW"}[code]
        row.update(peak_v=6)
        assert b.classify(row)=="RAIL_FAULT"
folder=b.ROOT/"logs"/"SIM"
folder.mkdir(parents=True)
b.save(folder/"motion-start.json",{})
with patch("builtins.input",side_effect=["B-OUT","6","SIM"]):b.failure_note()
assert b.read(folder/"additional-observation.json")["event"]=="6"
import pcb,json,zipfile,os
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec
m=b.verify()
assert m["supply"]=="PCB_B_TPS5430"
# Throwaway key and dummy ELF. No hardware credential is created.
sk=ec.generate_private_key(ec.SECP256R1())
dummy=dict(m,elf="00"*32,public_der=sk.public_key().public_bytes(
    serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo).hex())
h=pcb.evidence(bytes(32))
sig=sk.sign(b"ACT04"+(77).to_bytes(4,"little")+bytes(32)+h,ec.ECDSA(hashes.SHA256()))
sim=dict(boot=77,app=b.APP,supply=pcb.POWER,record="00"*32,permit=(h+sig).hex())
assert pcb.validate(sim,dummy)=="VALID"
assert pcb.validate(sim,m)=="INVALID_PERMIT"
for k,v,expect in [("boot",78,"INVALID_PERMIT"),("app","bad","FIRMWARE_MISMATCH"),
                    ("supply","EXT5_SWITCHED","POWER_PROFILE_MISMATCH"),("permit","00","INVALID_PERMIT")]:
    assert pcb.validate(dict(sim,**{k:v}),dummy)==expect
with patch.object(pcb,"version",return_value="3.1.0"):assert not pcb.dependencies()
with patch.object(pcb,"version",side_effect=pcb.PackageNotFoundError):assert pcb.dependencies()
print("PASS SIM signature, wrong signer, wrong app, boot, power, missing dependencies, 8 observations")
# Simulate only the host transaction, with a port that can return the archived SIM frames.
class Port:
    in_waiting=0
    def __init__(self):
        self.frames=[line+b"\n" for line in Path("example.log").read_bytes().splitlines() if line]
        self.sent=[]
        self.buf=b""
    def write(self,data):
        self.sent.append(data)
        if data==b"B status\n":self.buf=self.frames[0]
        elif data.startswith(b"D arm "):self.buf=self.frames[1]
        elif data.startswith(b"D GO "):self.buf=self.frames[2]
        elif data.startswith(b"D beat "):
            if data.endswith(b" 3\n"):self.buf=self.frames[3]
        elif data==b"\x03":self.buf=self.frames[4]
        else:raise AssertionError(data)
        return len(data)
    def read(self,n):
        data,self.buf=self.buf[:n],self.buf[n:]
        return data
state=Path("SIM-state")
state.mkdir()
(state/"installed.sha256").write_text(b.APP)
port=Port()
status=b.parse(port.frames[0].strip())
assert not pcb.device_checks(status,state,b.APP,sim)
for key,value,expected in [("fault",1,"FAULT_LATCHED"),("boot",79,"BOOT_MISMATCH"),
                           ("used",1,"ALREADY_USED"),("rev",300,"FIRMWARE_MISMATCH")]:
    assert expected in pcb.device_checks(dict(status,**{key:value}),state,b.APP,sim)
with patch.object(pcb.sys,"platform","win32"),patch.object(sys.stdin,"isatty",return_value=True),patch(
        "builtins.input",return_value="B-OUT"),patch.object(pcb,"fetch_status",return_value=dict(status,release=0)),patch.dict(
        os.environ,LOCALAPPDATA=str(b.ROOT/"tmp")):
    receipt=b.ROOT/"tmp/PetFeeder/ACT04/installed.sha256"
    receipt.parent.mkdir(parents=True)
    receipt.write_text(b.APP)
    assert not pcb.preflight(b)
    with zipfile.ZipFile(next((b.ROOT/"logs").glob("*/review-request.zip"))) as z:
        assert z.namelist()==["request.json"]
        data=json.loads(z.read("request.json"))
        assert data["issues"]==["MISSING_PERMIT","ELECTRICAL_REVIEW_REQUIRED"]
        assert set(data["status"])==set(pcb.FIELDS)
        assert not {"sid","token"} & data["status"].keys()
    sys.path.append(str(Path(__file__).resolve().parent))
    import reviewer
    assert reviewer.request_data(Path(z.filename),b.APP)==77
    # Disposable signature for an unrelated dummy ELF, never valid on the target.
    b.save(b.ROOT/"permit.json",sim)
    with patch.object(b,"verify",return_value=dummy),patch.object(pcb,"dependencies",return_value=False):
        assert pcb.preflight(b)
from types import SimpleNamespace
from tempfile import TemporaryDirectory
class ReadOnly(Port):
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def open(self):assert self.dtr==self.rts==False and self.port=="COM17"
readonly=ReadOnly()
with TemporaryDirectory() as tmp, patch.dict(sys.modules,{"serial":SimpleNamespace(Serial=lambda *a,**k:readonly)}),patch.object(b,"identity"):
    assert pcb.fetch_status(b,Path(tmp))["boot"]==77
    assert readonly.sent==[b"B status\n"]
print("PASS SIM status only, export allowlist, reviewer request, boot mismatch, fault, already used and READY")
boot=b.parse(port.frames[0].strip())["boot"]
for i in range(2):
    folder=b.ROOT/"logs"/str(i)
    folder.mkdir()
    with patch.object(b.secrets,"randbelow",return_value=41),patch.object(b.time,"sleep"),patch(
        "builtins.input",side_effect=["ZERO LED-DARK","GO 77","2","NORMAL","YES","","",""]):
        try:out=b.motion(port,folder,state,"neutral",1500,dict(boot=boot,app=b.APP))
        except ValueError as e:assert i==1 and "ALREADY_USED" in str(e)
        else:
            assert i==0 and out["exchange"] and len(out["width_us"])==5
            assert b.read(folder/"observed.json")["direction"]=="CW"
            assert b.classify(b.read(folder/"observed.json"))=="EVIDENCE_INCOMPLETE"
            assert len((folder/"capture.csv").read_text().splitlines())==6
assert port.sent.count(b"D GO 77 42\n")==port.sent.count(b"\x03")==1
print("PASS SIM 1 GO, STOP, 5 pulses exported, missing voltage retained, duplicate blocked")
