"""Replay 2026-12-29 isolated PAD-R1 data. No device access."""
import csv, hashlib, json, sys, tempfile, zipfile
from pathlib import Path
assert __debug__
z=Path("dist/windows_flash/PetFeeder-ACT02C-PAD-R1.zip")
assert hashlib.sha256(z.read_bytes()).hexdigest()=="b7abde21f76e6137ce19f26411989654a1a428c10b178ab337eb8f98f9501d3b"
root=Path("logs/act02c/logs")
flash=root/"20261229-154740-746433"
trial=root/"20261229-155347-124626"
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile(z) as a:a.extractall(tmp)
    sys.path.insert(0,tmp)
    import bench, board
    assert bench.verify()["released"]
    assert board.digest(flash/"partition.bin")==board.PART and board.digest(flash/"previous.bin")==board.PREVIOUS
    log=(flash/"stage-2.log").read_text()
    assert f'Wrote {(Path(tmp)/"app.bin").stat().st_size} bytes' in log and 'at 0x00010000' in log and 'Hash of data verified.' in log
    s=bench.report(trial/"rx.log")
    assert s==json.loads((trial/"summary.json").read_text()) and s["exchange"] and s["digital_samples_ok"]
    frames=[bench.parse(x) for x in (trial/"rx.log").read_bytes().splitlines() if x.startswith(b"@B ")]
    assert all(not any(f[k] for k in ("en","out","fault")) for f in frames)
    d=s["last"]
    events=[json.loads(x) for x in (trial/"io.jsonl").read_text().splitlines()]
    tx=[bytes.fromhex(x["attempt"]) for x in events[::2]]
    assert [len(x) for x in tx]==[x["written"] for x in events[1::2]]
    sid,t=d["sid"],d["token"]
    assert tx==[b'B status\n',f'C arm {sid} 1 1500\n'.encode(),f'C GO {t} {sid}\n'.encode(),
                *[f'C beat {t} {i}\n'.encode() for i in (1,2,3)],b'\x03']
    assert d["seq"]==3 and d["delta"]==[13,0,0,0,0] and d["hz"]==80000000
    assert d["count"]==10 and d["fenced"]==d["used"]==1 and d["next"]==0
    e=[d[f"e{i}"][1] for i in range(10)]
    with (trial/"capture.csv").open(encoding="utf-8-sig") as f:rows=list(csv.DictReader(f))
    assert len(rows)==5
    for i,r in enumerate(rows):
        assert int(r["pulse"])==i+1 and int(r["command_us"])==1500
        assert (e[2*i+1]-e[2*i])/80==float(r["width_us"])==1500.225
        if i:assert (e[2*i]-e[2*i-2])/80==float(r["period_since_previous_us"])==20000
    print("PASS archived package, backup, flash log, RX, TX, JSON, CSV. GO=1 beats=3 STOP=1")
    print("PAD PASS",s["width_us"],s["period_us"],"fence offset us",d["fence_us"]-d["pwm"],"window us",s["software_us"])
    print("GPIO1 sampled LOW, final PAD LOW, restored, fault=0, rail UNKNOWN, LED3 unreported. No retry.")
