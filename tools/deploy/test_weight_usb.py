"""Linux PTY smoke test for the Windows client, without hardware."""
import os
import pty
import select
import subprocess
import sys
import tempfile
from pathlib import Path

from weight import encode

for bad in ("feed", "weight hopper clear", "weight bowl tare\nweight hopper tare",
            "weight bowl calibrate nan", "weight hopper calibrate " + "1"*64):
    try:
        encode(bad)
    except ValueError:
        continue
    raise AssertionError(bad)

master, slave = pty.openpty()
commands = ["weight status", "weight hopper tare", "weight bowl calibrate 40",
            "weight bowl clear CONFIRM"]
with tempfile.TemporaryDirectory() as d:
    with subprocess.Popen([sys.executable, str(Path(__file__).with_name("weight.py").resolve()),
                           "--port", os.ttyname(slave)], cwd=d, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as p:
        try:
            p.stdin.write(("\n".join(commands + ["exit"]) + "\n").encode())
            p.stdin.flush()
            for command in commands:
                data = b""
                while len(data) < 64 and not data.endswith(b"\n"):
                    assert select.select([master], [], [], 3)[0]
                    data += os.read(master, 64)
                assert data == command.encode() + b"\n"
                replies = ["STATUS hopper", "PARAM hopper", "STATUS bowl", "PARAM bowl"] if command == commands[0] else ["OK mock"]
                for line in ["DATA example"] + replies:
                    os.write(master, ("I (501) weighing: " + line + "\r\n").encode())
            output = p.communicate(timeout=4)[0]
            assert output.count(b"OK mock") == 3 and b"PARAM bowl" in output
            assert b"DATA example" in next(Path(d).glob("*.log")).read_bytes()
        finally:
            if p.poll() is None:
                p.kill()
os.close(master)
os.close(slave)
print("PTY: LF commands, status pair, 3 replies, input validation and capture OK")
