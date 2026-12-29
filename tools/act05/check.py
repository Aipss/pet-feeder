"""Extracted Windows client. No device, key, or real permit."""
import sys,hashlib,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()))
import bench as b
assert b.verify()["released"] is False
assert b.APP=="18f0d567c646fb0168db831c619a0cf7696080fdc0b597b2878bb0b1cd0d1d40"
for action in ["neutral","jog"]:
    args=[sys.executable,"-B","bench.py",action]+(["1480"] if action=="jog" else [])
    p=subprocess.run(args,capture_output=True,timeout=5)
    assert p.returncode and b"no electrical approval" in p.stderr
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
with patch("builtins.input",side_effect=["EXT-OUT","6","SIM"]):b.failure_note()
assert b.read(folder/"additional-observation.json")["event"]=="6"
for ticket in [{},dict(app=b.APP,supply="EXT5_SWITCHED",permit="00",record="00")]:
    with patch.object(b.Path,"is_file",return_value=True),patch.object(b,"read",return_value=ticket),patch.object(b,"identity") as identity:
        try:b.run("neutral")
        except ValueError as e:assert "approval" in str(e)
        else:raise AssertionError
        identity.assert_not_called()
print("PASS 8 observations, calibration, unknown/unsafe, failure note, unsigned and wrong-profile/evidence HOLD")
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
port=Port()
boot=b.parse(port.frames[0].strip())["boot"]
for i in range(2):
    folder=b.ROOT/"logs"/str(i)
    folder.mkdir()
    with patch.object(b.secrets,"randbelow",return_value=41),patch.object(b.time,"sleep"),patch(
        "builtins.input",side_effect=["ZERO LED-DARK","GO 77","2","NORMAL","YES","","",""]):
        try:out=b.motion(port,folder,state,"neutral",1500,dict(boot=boot,app=b.APP))
        except ValueError as e:assert i==1 and "already used" in str(e)
        else:
            assert i==0 and out["exchange"] and len(out["width_us"])==5
            assert b.read(folder/"observed.json")["direction"]=="CW"
            assert b.classify(b.read(folder/"observed.json"))=="EVIDENCE_INCOMPLETE"
            assert len((folder/"capture.csv").read_text().splitlines())==6
assert port.sent.count(b"D GO 77 42\n")==port.sent.count(b"\x03")==1
print("PASS SIM 1 GO, STOP, 5 pulses exported, missing voltage retained, duplicate blocked")
