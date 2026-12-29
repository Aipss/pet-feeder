"""Local PTY + actual firmware RX, tick, trace and TX with fake registers."""
import os,pty,subprocess,sys,io,tty
from pathlib import Path
import serial
sys.path.insert(0,str(Path(__file__).parent/"windows"))
from diagnostic import Session,replay

def exercise(mode,action,answer="ISOLATED 77"):
    h=Path("firmware/petfeeder/build/host-act02")
    master,slave=pty.openpty()
    tty.setraw(slave)
    rx,trace=io.BytesIO(),io.StringIO()
    used=[]
    exe=h/"field-peer"
    with serial.Serial(os.ttyname(slave),115200,timeout=.005,write_timeout=.04) as port:
        proc=subprocess.Popen([exe,mode],stdin=master,stdout=master)
        os.close(master)
        try:
            s=Session(port,rx,trace)
            try:
                d=s.run(action,lambda _:answer,lambda:used.append(True))
            except ValueError as exc:
                if action!="once" or not (mode=="sealed" or answer=="cancel"):
                    raise
                assert b" enabled " not in rx.getvalue()
                assert "6469616720474f20" not in trace.getvalue()
                print("PASS",mode,action,answer,"deny",exc)
                return
            assert mode!="sealed" or action!="once"
            if action=="once":
                assert used==[True] and d["valid"]==2 and d["id"]==77
                assert d["class"]==("TRANSIENT_READBACK_HIGH" if mode=="transient" else "IMMEDIATE_LOW")
                assert d["digital_only"]==(mode=="normal")
                path=Path("logs/actuator02")/("SIM-"+mode+".log")
                path.write_bytes(rx.getvalue())
                path.with_suffix(".jsonl").write_text(trace.getvalue())
                assert replay(path)==d
                print("PASS",mode,action,d["class"],d["short"],"host clock only")
            else:
                assert not used and d["event"]==("off" if action=="stop" else "status")
                print("PASS",mode,action)
        finally:
            port.close()
            os.close(slave)
            assert proc.wait(timeout=4)==0

for a in ("status","stop"):
    exercise("normal",a)
exercise("normal","once","cancel")
exercise("normal","once")
exercise("transient","once")
