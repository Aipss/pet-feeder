"""Exercise D02's original file recorder with B's synthetic USB output."""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "tools/feeding/tests"))
from sense_test import Recorder, frame
from analysis import readlog

records = [line for line in Path(sys.argv[2]).read_bytes().splitlines()
           if line.startswith(b"@B3 ")]
assert len(records) == 7
with tempfile.TemporaryDirectory() as root:
    rec = Recorder(root, "SYNTHETIC_MIX")
    stream = bytearray()
    try:
        for i, row in enumerate(records):
            ms = 1000 + 400 * i
            data = (frame(ms) + "\n").encode() + row + b"\n@B3X %d 5 #\n" % ms
            stream.extend(data)
            for offset in range(0, len(data), 13):
                rec.event("rx", ms / 1000, data[offset:offset+13])
    finally:
        rec.close()
    raw = rec.path / "rx.bin"
    assert raw.read_bytes() == stream
    with (rec.path / "pairs.csv").open(encoding="utf-8-sig") as f:
        pairs = list(csv.DictReader(f))
    rows, d1, _, stats = readlog(raw)
    assert not rec.locked and len(pairs) == len(rows) == len(d1) == len(records)
    assert all(d["behavior"] == "UNKNOWN" for d in d1)
    assert stats["invalidations"] == 7 and stats["reported_drops"] == 2
    assert rows[2]["rule_a_state"] == "EATING" and rows[-1]["rule_a_state"] == "UNKNOWN"
    print("PASS D02: 13-byte chunks, 7 D1 pairs, 7 B3, 7 B3X, byte-identical rx.bin,"
          " 2 simulated drops, no D1 behavior inferred")
