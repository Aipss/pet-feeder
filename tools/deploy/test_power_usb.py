"""Linux PTY and injected pyserial failures only. No hardware."""
import io
import os
import pty
import select
import threading
import time
import serial
from power import DRY, REAL, duration, run, parse

for bad in ("servo power on 99","servo power on 2001","servo power on 100\nservo power on 500",
            "servo power on +100","servo power GO 42","servo pwm 1400"):
    try:
        duration(bad)
    except ValueError:
        continue
    raise AssertionError(bad)


def frame(profile, event, token=42, state="off", reason="idle"):
    en = int(state == "on" and profile == REAL)
    return (f"@R2 {profile} {event} id={token} state={state} GPIO1={en} GPIO2=input/0 "
            f"fault=0 reason={reason} ms=500 start_us=100 off_us=500100 high_read={int(profile==REAL)} "
            "low_read=1 at_us=500101 beats=3 valid=3 invalid=0 seq=3 missing=0 gap_us=40000 "
            "rx=350 cmds=5 malformed=0 service_us=20000 backlog=25 peak=0 reject=0 "
            "weight_us=40000 tx_fail=0 tx_us=42 lost=0 trunc=0 log_drop=0 "
            "rx_stack=1000 tx_stack=1200 heap_min=45000 quiet=0 rail=unknown #\n").encode()


def case(mode):
    dry = mode in ("timeout", "blocked", "partial", "disconnect")
    profile = DRY if dry else REAL
    master, slave = pty.openpty()
    trace = io.StringIO()
    sent = []
    summary = {}
    failures = []
    done = threading.Event()

    def peer():
        token = 42
        while not done.is_set():
            if not select.select([master], [], [], .03)[0]:
                continue
            line = os.read(master, 512).decode().strip()
            op = line.split()[2]
            if op == "start":
                token = int(line.split()[-1])
            if op == "beat":
                if mode in ("blocked","partial","disconnect") or not line.endswith(" 3"):
                    continue
                reply = frame(profile,"end",reason="deadline")
            elif op == "on":
                reply = frame(profile,"challenge",state="armed")
            elif op in ("GO","start"):
                reply = frame(profile,"enabled",token,"on")
                if mode == "blocked":
                    continue
                if mode == "partial":
                    reply = reply[:30]
                if mode == "disconnect":
                    os.close(master)
                    return
            else:
                reply = frame(profile,"off" if op == "stop" else op,token)
            os.write(master,reply[:16])
            time.sleep(.002)
            os.write(master,reply[16:])

    with serial.Serial(os.ttyname(slave), timeout=.01, write_timeout=.1) as port:
        original = port.write

        def inject(data):
            assert threading.current_thread() is threading.main_thread()
            sent.append(data.decode().strip())
            if mode == "timeout" and b" beat " in data:
                time.sleep(.105)
                raise serial.SerialTimeoutException("Write timeout")
            return original(data)

        port.write = inject
        task = threading.Thread(target=peer, daemon=True)
        task.start()
        answers = iter(["servo power "+(mode if mode in ("status","off") else "on 500"),
                        "cancel" if mode == "cancel" else "GO 42"])

        def ask(_):
            os.write(master,b"I (42) vision: during prompt\n")
            time.sleep(.035)
            assert "during prompt" in trace.getvalue()
            return next(answers)

        try:
            run(port, trace, ask, "suite" if dry else "manual", summary)
        except (OSError, ValueError, RuntimeError) as exc:
            failures.append(exc)
        finally:
            done.set()
            task.join(1)
            if mode != "disconnect":
                os.close(master)
            os.close(slave)
    assert bool(failures) == dry, (mode, failures, trace.getvalue())
    if dry:
        assert sum(" start " in s for s in sent) == 1 and sent[-1]=="usb bench stop"
        assert all(s.startswith("usb bench ") for s in sent)
        assert "ABORT" in trace.getvalue()
        if mode == "timeout":
            assert isinstance(failures[0], serial.SerialTimeoutException)
            assert summary["write_timeouts"] == 1 and len(sent)==4
        elif mode in ("partial","blocked"):
            assert any(" beat " in s for s in sent) and isinstance(failures[0],TimeoutError)
    elif mode in ("done","cancel"):
        assert sent.count("servo power off")==1
        assert sent.count("servo power GO 42")==int(mode=="done")
    print("PASS PTY", mode, [s.split()[2] for s in sent])


for test in ("status","off","cancel","done","timeout","blocked","partial","disconnect"):
    case(test)
for data in (frame(REAL,"status"), frame(DRY,"status")[:-3],
             frame(DRY,"status").replace(b"GPIO1=0", b"GPIO1=1"),
             frame(DRY,"status").replace(b" fault", b" I (30) vision: fault")):
    try:
        parse(data.decode().strip(),DRY)
    except (RuntimeError, ValueError):
        continue
    raise AssertionError(data)
print("PASS wrong profile, incomplete, unsafe and interleaved frames rejected")
