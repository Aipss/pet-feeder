"""Run dry power.py through a Linux PTY to the C++ host build. No device paths."""
import io
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import threading
import time

import serial
import power_r3 as power

sim = Path(__file__).resolve().parents[2]/"firmware/petfeeder/build/host-r3/r3_1"


def test(mode):
    master, slave = pty.openpty()
    stop = threading.Event()
    trace = io.StringIO()
    origin = time.monotonic()
    summary = {}
    with subprocess.Popen([sim, "peer"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def board():
            buf = b""
            while not stop.is_set():
                if select.select([master], [], [], .005)[0]:
                    buf += os.read(master, 512)
                lines = buf.split(b"\n")
                buf = lines.pop()
                for line in lines or [b""]:
                    assert not line or line.startswith((b"usb bench ", b"weight status", b"STOP"))
                    now = int((time.monotonic()-origin)*1e6)
                    proc.stdin.write(str(now).encode()+b" "+line+b"\n")
                    proc.stdin.flush()
                    while True:
                        reply = proc.stdout.readline()
                        if reply == b"~\n":
                            break
                        assert reply
                        os.write(master, reply)

        try:
            with serial.Serial(os.ttyname(slave), timeout=.01, write_timeout=.1) as port:
                peer = threading.Thread(target=board, daemon=True)
                peer.start()
                power.run(port, trace, mode=mode, summary=summary)
            f=summary["diagnostics"][-1]
            assert not f["pending"] and f["rail"]=="unknown"
            if mode in power.INJECT:
                assert summary["inhibit"] and f["fault"] and f["extra_off"]
                assert any(v["off_applied"] for v in summary["diagnostics"])
            print("PASS",mode, f["result"], f["samples"], f["input_bits"], f["fault"],flush=True)
            assert summary["write_timeouts"] == 0
            assert " plan=" in trace.getvalue() and " actual=" in trace.getvalue()
        except BaseException:
            print(trace.getvalue()[-2400:])
            raise
        finally:
            stop.set()
            peer.join(1)
            proc.stdin.close()
            proc.wait(timeout=2)
            os.close(master)
            os.close(slave)


if __name__ == "__main__":
    for mode in ("status", "stop", *power.INJECT, "faults"):
        test(mode)
    if "--long" in sys.argv:
        test("suite")
