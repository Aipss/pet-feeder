"""No physical device. Local PTY runs the actual staged C++ dispatcher with stubs."""
import os,pty,subprocess,sys,io,tty,json
from pathlib import Path
import serial
h=Path(sys.argv[1])
sys.path.insert(0,str(h))
from diagnostic import Session,replay,pristine,loss
for mode,action in (("normal","status"),("normal","stop"),("clean","once"),("normal","once"),("transient","once"),("cancel","once")):
    master,slave=pty.openpty()
    tty.setraw(slave)
    rx,trace=io.BytesIO(),io.StringIO()
    used=[]
    with serial.Serial(os.ttyname(slave),115200,timeout=.005,write_timeout=.04) as port:
        proc=subprocess.Popen([h/"field-peer",mode],stdin=master,stdout=master)
        os.close(master)
        try:
            s=Session(port,rx,trace)
            try:
                d=s.run(action,lambda _:"cancel" if mode=="cancel" else "ISOLATED 77",lambda:used.append(1))
            except ValueError as exc:
                if mode!="cancel": raise
                assert used==[1] and "authorization cancelled" in str(exc)
                assert "6469616720474f20" not in trace.getvalue() and "030a" not in trace.getvalue()
                assert any(json.loads(x).get("hex")=="03" for x in trace.getvalue().splitlines())
                print("PASS cancel consumed, ETX attempted without GO")
                continue
            assert not loss(d) and d["tx_fail"]==d["log_drop"]==(0 if mode=="clean" else 3)
            if action=="once":
                assert used==[1] and d["complete_exchange"] and d["post_stop"]["GPIO1"]==0
                assert d["class"]==("IMMEDIATE_LOW" if mode=="clean" else "SHUTDOWN_UNCONFIRMED")
                assert d["observed_sequence"]==("TRANSIENT_READBACK_HIGH" if mode=="transient" else "IMMEDIATE_LOW")
                assert d["fault"]==(mode=="transient") and d["digital_only"]==(mode=="clean")
                path=Path("logs/act02a-review")/("SIM-"+mode+".log")
                path.write_bytes(rx.getvalue())
                assert replay(path)==d
                print("PASS",mode,d["class"],d["observed_sequence"],"fault",d["fault"],"digital_only",d["digital_only"])
            else:
                assert not used
                assert (d["stable_preflight"] and pristine(d)) if action=="status" else d["off_applied"]
                print("PASS",mode,action)
        finally:
            port.close()
            os.close(slave)
            assert proc.wait(timeout=5)==0
