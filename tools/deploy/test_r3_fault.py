"""R3 PTY fault replay. All peer replies derive from mock-register C++ frames."""
import io
import os
from pathlib import Path
import pty
import select
import subprocess
import threading
import time

import serial
import power_r3 as r3

host = Path(__file__).resolve().parents[2]/"firmware/petfeeder/build/host-r3"
lines = subprocess.check_output([host/"r3_0","delayed"],timeout=3).splitlines()
off, _, status = [s+b"\n" for s in lines if s.startswith(b"@R2")]
end = status.replace(b" status ", b" end ")
for bad in (status[:-6], status.replace(b" low_now=1",b""), status.replace(b" #",b" fault=0 #")):
    try:
        r3.parse(bad.decode().strip(),r3.REAL)
    except ValueError:
        continue
    raise AssertionError("Damaged frame accepted")


def test(mode):
    master,slave=pty.openpty()
    done=threading.Event()
    sent=[]
    def peer():
        while not done.is_set():
            if select.select([master],[],[],.02)[0]:
                command=os.read(master,512).strip()
                sent.append(command)
                if mode=="blocked":
                    continue
                if mode=="partial":
                    os.write(master,status[:70])
                    continue
                frame=off if command in (b"STOP", b"servo power off") else status
                os.write(master,end+frame[:100])
                time.sleep(.005)
                os.write(master,frame[100:])
    with serial.Serial(os.ttyname(slave), timeout=.01, write_timeout=.1) as port:
        t=threading.Thread(target=peer,daemon=True)
        t.start()
        log=io.StringIO()
        c=r3.Client(port,log,r3.REAL)
        try:
            if mode in ("partial","blocked"):
                try:
                    c.query()
                    raise AssertionError("Missing reply accepted")
                except TimeoutError:
                    assert sent==[b"servo power status"]
            else:
                f=c.query()
                assert c.inhibit and not c.error and f["first_input"] and f["low_now"] and f["fault"]
                try:
                    c.send("servo power on 500")
                    raise AssertionError("Client authorized after fault")
                except RuntimeError:
                    pass
                for _ in range(2):
                    ack,after=c.stop_capture()
                    assert ack["off_applied"] and after==f and c.reader.is_alive()
                assert sent==[b"servo power status"]+[b"STOP",b"servo power status"]*2
        finally:
            c.close()
            done.set()
            t.join(1)
            os.close(master)
            os.close(slave)
        if mode=="partial":
            assert "PARTIAL" in log.getvalue()
        print("PASS R3 PTY",mode,sent)

for mode in ("fault","blocked","partial"):
    test(mode)


class Timeout:
    def __init__(self):
        self.writes=[]
    def read(self,n):
        time.sleep(.005)
        return b""
    def write(self,data):
        self.writes.append(data)
        raise serial.SerialTimeoutException("simulated")

port=Timeout()
c=r3.Client(port,io.StringIO(),r3.DRY)
try:
    c.send("usb bench beat 77 1")
except serial.SerialTimeoutException:
    assert c.timeouts==1
try:
    c.send("usb bench start 500 78")
    raise AssertionError("Retry accepted")
except RuntimeError:
    assert len(port.writes)==1
finally:
    c.close()
print("PASS R3 simulated write timeout inhibits restart")
