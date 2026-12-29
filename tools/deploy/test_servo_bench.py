"""Bounded PTY test. Never opens a physical port."""
import os
import pty
import select
import subprocess
import sys
import tempfile
from pathlib import Path

from servo_bench import trial

for invalid in ["servo power on", "servo arm B1 DISCONNECTED 2001",
                "servo arm B2 B1_OK_PIN2_CLEAR 1299 200", "servo arm B4 B3_OK_FORWARD 1490 301",
                "servo arm B3 B2_OK_UNLOADED 1490 200\nservo go 1"]:
    try:
        trial(invalid)
    except ValueError:
        continue
    raise AssertionError(invalid)


def simulate(confirm):
    master, slave = pty.openpty()
    command = "servo arm B2 B1_OK_PIN2_CLEAR 1401 160"
    with tempfile.TemporaryDirectory() as d, subprocess.Popen(
            [sys.executable, "-B", str(Path(__file__).with_name("servo_bench.py").resolve()),
             "--port", os.ttyname(slave)], cwd=d, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE) as p:
        def reply(line):
            os.write(master, ("I (1) H05-B: " + line + "\r\n").encode())

        def read():
            buf = b""
            while not buf.endswith(b"\n"):
                assert select.select([master], [], [], 2)[0]
                buf += os.read(master, 1)
                assert len(buf) < 64
            return buf.decode().strip()
        try:
            p.stdin.write((command + "\n" + confirm + "\n").encode())
            p.stdin.flush()
            assert read() == command
            reply("accepted state=armed reason=idle EN=0 stage=2 us=1401 ms=160 token=123")
            if confirm == "GO 123":
                assert read() == "servo go 123"
                for _ in range(3):
                    assert read() == "servo beat 123"
                reply("end state=off reason=done EN=0 stage=2 us=1401 ms=160 token=0")
            assert read() == "servo stop"
            reply("stop state=off reason=stopped EN=0 stage=2 us=1401 ms=160 token=0")
            assert p.wait(timeout=3) == 0
        finally:
            if p.poll() is None:
                p.kill()
            os.close(master)
            os.close(slave)


simulate("GO 123")
simulate("GO 321")
print("PTY bench confirmation, rejection, beats, stop and replies OK")
