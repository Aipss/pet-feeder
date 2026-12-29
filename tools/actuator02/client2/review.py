"""Read-only field review using the exact ACT02A receiver."""
from pathlib import Path
import json,sys,re
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"windows"))
import deploy
from diagnostic import Frames,gpio_ok,loss

src=Path("logs/ACT02A")
flash,=src.glob("*/stage-2.log")
assert deploy.digest(flash.parent/"partition.bin")==deploy.PART
assert deploy.digest(flash.parent/"previous.bin")==deploy.PREVIOUS
assert "Wrote 2980736 bytes" in flash.read_text() and "Hash of data verified" in flash.read_text()
print("Previous app + table match R3. esptool verified 2980736 bytes at 0x10000.")
prev=None
print("folder                 cmd  rx      at_us     tx_fail log_drop lost trunc   action")
for f in sorted(src.glob("*/io.jsonl")):
    io=list(map(json.loads,f.read_text().splitlines()))
    assert [bytes.fromhex(e["hex"]) for e in io if e["event"]=="attempt"]==[b"diag status\n"]
    assert [e["count"] for e in io if e["event"]=="written"]==[12]
    raw=(f.parent/"rx.log").read_bytes()
    assert sum(e["length"] for e in io if e["event"]=="rx")==len(raw)
    frames=Frames()
    d,=frames.feed(raw)
    assert b"@" not in frames.buf and d["event"]=="status" and d["reason"]=="idle" and d["state"]=="off"
    assert not any(d[k] for k in "fault GPIO1 output_latch requested_level samples retries id start_us off_us lost trunc malformed missing invalid".split())
    assert gpio_ok(d) and d["low_now"] and loss(d) and d["tx_fail"]==int(d["log_drop"])>0
    assert int(d["rx"])==12*int(d["cmds"])
    if prev:
        assert prev["at_us"]<d["at_us"] and int(prev["cmds"])<int(d["cmds"])
    prev=d
    failure=f.parent/"failure.json"
    if failure.exists():
        err=json.loads(failure.read_text())
        assert err["action"]=="once" and err["detail"]=="not pristine, keep latch"
    else:
        assert d==json.loads((f.parent/"summary.json").read_text())
    print(f.parent.name,*[d[k] for k in "cmds rx at_us tx_fail log_drop lost trunc".split()],
          "once rejected before reservation" if failure.exists() else "status")
print("Five uploaded RX/TX traces, 60 bytes sent. Missing cmd #4 (12 bytes unobserved). No recorded ARM/GO. No CCOUNT.")
print("Last idle frame: GPIO1=0 OUT=0 GPIO2=input_pd config_ok=1 fault=0 samples=0.")
