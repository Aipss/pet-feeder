"""Read-only audit of the December 28 ACT02A CLIENT2 evidence."""
from pathlib import Path
import json,csv,sys,hashlib
pkg=Path("dist/windows_flash/PetFeeder-ACT02A-GPIO-CLIENT2.zip")
assert hashlib.sha256(pkg.read_bytes()).hexdigest()=="543d874c0338c1e965c291ca27853f0b4c3c884f8cfada03cfaaa4540c5ab460"
sys.path.insert(0,str(pkg.resolve()))
from diagnostic import Frames,replay,summary,gpio_ok
paths=sorted(Path("logs/ACT02A-CLIENT2/logs").glob("*/rx.log"))
assert len(paths)==3
for i,p in enumerate(paths):
    root=p.parent
    raw=p.read_bytes()
    io=list(map(json.loads,(root/"io.jsonl").read_text().splitlines()))
    tx=[bytes.fromhex(x["hex"]) for x in io if x["event"]=="attempt"]
    assert [x["count"] for x in io if x["event"]=="written"]==list(map(len,tx))
    f=Frames()
    n=0
    frames=[]
    for e in io:
        if e["event"]=="rx":
            m=n+e["length"]
            frames.extend(f.feed(raw[n:m]))
            n=m
    assert len(raw)==n and not f.buf.strip()
    d=replay(p)
    data=json.loads((root/"summary.json").read_text())
    if i==1: assert data.pop("stable_preflight")==True
    assert data==d and summary(d)==(root/"summary.txt").read_text().strip()
    assert all(gpio_ok(x) for x in frames)
    assert frames[-1]["rx"]==sum(map(len,tx)) and frames[-1]["cmds"]==len(tx)
    print(root.name, f.events,"TX bytes",frames[-1]["rx"],"first_us",frames[0]["at_us"],"tx_fail/log_drop",d["tx_fail"],d["log_drop"])
    s=b"diag status\n"
    if i<2:
        assert tx==[s]*(i+1) and not d["id"] and not d["samples"]
        continue
    token=str(d["id"]).encode()
    assert tx==[s,s,b"diag arm B_REMOVED SERVO_REMOVED\n",s,b"diag GO "+token+b"\n",
        b"diag beat "+token+b" 1\n",b"diag beat "+token+b" 2\n",b"\x03"]
    assert d["complete_exchange"] and not d["digital_only"] and not d["release"]
    assert all(x["tx_fail"]==x["log_drop"]==5 and not x["lost"] and not x["trunc"] for x in frames)
    assert frames[4]["GPIO1"]==frames[4]["output_latch"]==1
    assert frames[-1]["off_applied"] and not frames[-1]["requested_level"]
    assert all(x["fault"] and not x["GPIO1"] and not x["output_latch"] for x in frames[-3:])
    assert d["first_input"]==d["first_config_ok"]==d["retries"]==d["rewrite_before"]==1
    assert not d["first_latch"] and d["trigger"]=="deadline" and d["window_us"]==106694
    assert d["class"]=="SHUTDOWN_UNCONFIRMED" and d["observed_sequence"]=="TRANSIENT_READBACK_HIGH"
    with (root/"summary.csv").open(encoding="utf-8-sig") as fh:
        rows=list(csv.DictReader(fh))
    assert len(rows)==d["pairs"]==4
    for j,row in enumerate(rows):
        assert row=={k:str(v) for k,v in d["short"][j].items()}
        a,v,w,b=map(int,d["p"+str(j)].split(","))
        assert not ((v|w)&2) and (a-int(rows[0]["ccount_start"]))%2**32==int(row["offset_cycles"])
    assert all(not (r["input"] or r["latch"]) for r in d["slow"][1:])
    print("tick offsets us",[r["board_us"]-d["first_us"] for r in d["slow"][1:]])
    print("end snapshot offset us",frames[5]["at_us"]-d["first_us"])
    print("STOP ack offset us",frames[-1]["at_us"]-d["first_us"])
    print(summary(d))
print("PASS file consistency only. Trial consumed. GPIO readback fault reproduced. B1 HOLD.")
