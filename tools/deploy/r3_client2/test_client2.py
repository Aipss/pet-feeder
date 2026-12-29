"""Offline only. Use the archived client and a scripted in-memory serial peer."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from zipfile import ZipFile
import serial

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT/"dist/windows_flash/H05-B1-PWR-R3-500MS-ONCE.zip"
TOKEN = "3317057534"
GO = "GO "+TOKEN
ARM = "servo power on 500"
STATUS = "servo power status"
WIRE = "servo power "+GO


def entry(path):
    spec = importlib.util.spec_from_file_location("entry", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Peer:
    def __init__(self, mode, template):
        self.sent = []
        self.mode = mode
        self.template = template
        self.q = queue.Queue()
        self.beats = 0

    def reply(self, event, **changes):
        f = dict(self.template, id=TOKEN, ms=500, beats=self.beats, valid=self.beats,
                 seq=self.beats, start_us=1000, off_us=501000)
        f.update(changes)
        line = "@R2 H05-B1-PWR-R3 "+event+" "+" ".join(f"{k}={v}" for k,v in f.items())+" #\n"
        for i in range(0,len(line),300):
            self.q.put(line[i:i+300].encode())

    def read(self,n):
        try:
            return self.q.get(timeout=.005)
        except queue.Empty:
            return b""

    def write(self,data):
        cmd = data.decode().rstrip("\n")
        self.sent.append(cmd)
        if cmd == STATUS:
            self.reply("status")
        elif cmd == ARM:
            self.reply("challenge",state="armed")
        elif cmd == WIRE:
            if self.mode=="timeout":
                raise serial.SerialTimeoutException("mock timeout")
            if self.mode=="partial":
                return len(data)-1
            if self.mode!="no_enabled":
                self.reply("enabled",state="on",GPIO1=1,input_level=1,output_latch=1,requested_level=1)
            if self.mode in ("normal","no_stop","fault"):
                def end():
                    if self.mode=="fault":
                        self.reply("end",state="fault",fault=1,reason="gpio_readback_fault",low_read=0)
                    else:
                        self.reply("end")
                import threading
                threading.Timer(.500,end).start()
        elif cmd.startswith("servo power beat "+TOKEN+" "):
            self.beats += 1
        elif cmd in ("STOP","servo power off"):
            if self.mode!="no_stop":
                self.reply("off",off_applied=1)
        else:
            raise AssertionError(cmd)
        return len(data)


def run(tmp):
    old = tmp/"archive"
    with ZipFile(BASE) as z:
        z.extractall(old)
    prev = entry(old/"b1.py")
    if len(sys.argv)>1:
        with ZipFile(sys.argv[1]) as z:
            z.extractall(tmp/"package")
        new = entry(tmp/"package/b1.py")
        new.verify()
        deps = new.ROOT/"client"
    else:
        new = entry(Path(__file__).with_name("b1.py"))
        deps = old/"client"
    sys.path.insert(0,str(deps))
    import power
    line = subprocess.check_output([ROOT/"firmware/petfeeder/build/host-r3/r3_0","normal"],text=True,timeout=3).splitlines()[-1]
    template = power.parse(line,new.NAME)
    del template["event"]

    def trial(label, answer=GO, mode="normal", initial=ARM, legacy=False, expected="COMPLETED"):
        folder = tmp/label
        folder.mkdir()
        peer = Peer(mode,template)
        s = dict(completed=False)
        a = new.Attempt(peer,s,label)
        module = prev if legacy else new
        marker = folder/"B1-500.used"
        initial_bad = expected=="INITIAL_COMMAND_MISMATCH"
        if mode=="used":
            marker.write_text("previous")
        def respond(prompt):
            if not peer.sent:
                return initial
            assert marker.exists()
            if mode=="late":
                a.arm -= 16
            if mode=="cancel":
                raise KeyboardInterrupt
            return answer
        with patch.object(module,"ROOT",folder), patch("sys.stdin.isatty",return_value=True),patch("builtins.input",respond),contextlib.redirect_stdout(io.StringIO()):
            try:
                power.run(peer if legacy else a,io.StringIO(),"manual",s,
                          prev.manual_input("once",label) if legacy else a.ask)
                module.check_once(s)
                s["completed"] = True
            except (RuntimeError,KeyboardInterrupt,TimeoutError,serial.SerialTimeoutException,OSError) as exc:
                s["abort"] = repr(exc)
            if not legacy:
                a.finish()
        count = peer.sent.count(WIRE)
        assert count <= 1 and peer.sent.count(ARM)<=1
        assert s["rail"]=="unknown"
        if initial_bad or mode=="used":
            assert not peer.sent
            if mode=="used":
                assert marker.read_text()=="previous" and "FileExistsError" in s["abort"]
        else:
            assert marker.exists() and peer.sent[:2]==[STATUS,ARM] and peer.sent[-2:]==["STOP",STATUS]
        if legacy:
            assert not count and not s["completed"] and "Attempt aborted" in s["abort"]
        else:
            assert expected in (s["input_status"],s["go"],s["outcome"],s["shutdown"]), (label,s)
            assert s["completed"] == (expected=="COMPLETED")
            assert count == int(s["input_status"]=="AUTHORIZATION_MATCH")
            if count:
                assert WIRE in peer.sent
            if expected=="COMPLETED":
                assert s["go"]=="ENABLE_CONFIRMED" and s["end_frame"] and peer.beats>0
            if mode in ("timeout","partial","no_enabled","no_end","no_stop"):
                assert s["uncertain"]
            if mode in ("timeout","partial"):
                assert s["outcome"]=="UNCERTAIN"
            if mode=="fault":
                assert s["inhibit"]
        print("PASS",label,"GO writes",count,expected)
        return peer

    trial("old-leading-space"," "+GO,legacy=True,expected="old-generic-abort")
    for name,left,right in [("exact","",""),("field-space"," ",""),("multiple","   ",""),
                            ("tail",""," "),("both"," "," "),("tab","\t","\t")]:
        trial(name,left+GO+right,initial=ARM if name=="field-space" else left+ARM+right)
    for name,v in [("internal","GO  "+TOKEN),("missing",TOKEN),("lower",GO.lower()),
                   ("wrong","GO 3317057535"),("empty",""),("nbsp","\xa0"+GO),("wide","ＧＯ "+TOKEN),
                   ("extra",GO+"\nSTOP"),("leading-zero","GO 0"+TOKEN),("internal-tab","GO\t"+TOKEN)]:
        trial(name,v,expected="AUTHORIZATION_MISMATCH")
    for i,v in enumerate(("servo power on 1000","servo power on 2000",ARM+"\nSTOP","servo  power on 500","\xa0"+ARM)):
        trial("initial"+str(i),initial=v,expected="INITIAL_COMMAND_MISMATCH")
    for mode,expected in [("late","AUTHORIZATION_TIMEOUT"),("cancel","INPUT_CANCELLED"),
                          ("timeout","GO_WRITE_UNCERTAIN"),("partial","GO_WRITE_UNCERTAIN"),
                          ("no_enabled","GO_SENT_BUT_UNCONFIRMED"),("no_end","ENABLE_ABORTED"),
                          ("no_stop","SHUTDOWN_UNCONFIRMED"),("fault","ENABLE_ABORTED"),("used","NOT_ENTERED")]:
        trial(mode,mode=mode,expected=expected)
    if len(sys.argv)>1:
        peer = Peer("normal",template)
        from unittest.mock import MagicMock
        fake = MagicMock()
        fake.read = peer.read
        fake.write = peer.write
        fake.__enter__.return_value = fake
        with patch("serial.Serial",return_value=fake), patch("sys.stdin.isatty",return_value=True), patch(
                "builtins.input",side_effect=[ARM," "+GO]), contextlib.redirect_stdout(io.StringIO()):
            new.capture("once")
            with patch.object(sys,"argv",["b1.py","once","--port","COM17"]):
                try:
                    new.main()
                except SystemExit as e:
                    assert "already claimed" in str(e)
                else:
                    raise AssertionError("Reused marker")
            new.capture("status")
            new.capture("off")
        reports = [json.loads(p.read_bytes()) for p in (new.ROOT/"logs").glob("*.json")]
        assert len(reports)==3 and all(r["completed"] and r["rail"]=="unknown" for r in reports)
        assert any(r.get("authorization_trimmed") and not r["uncertain"] for r in reports)
        assert peer.sent.count(WIRE)==1
        print("PASS packaged capture once, JSON, marker, status and off")
        path = deps/"power.py"
        path.write_bytes(path.read_bytes()+b" ")
        try:
            new.verify()
        except ValueError as exc:
            assert "client/power.py" in str(exc)
            print("PASS tampered dependency rejected")
        else:
            raise AssertionError("Tamper accepted")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp, patch("serial.Serial",side_effect=AssertionError("No hardware")):
        run(Path(temp))
