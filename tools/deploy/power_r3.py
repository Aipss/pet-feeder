"""R3 readback diagnostics. Packaged as power.py with the unchanged R2 transport."""
import argparse
from datetime import datetime
import json
import re
import secrets
import time
from pathlib import Path

import serial
if Path(__file__).name == "power.py":
    import r2_transport as base
else:
    import power as base

REAL = "H05-B1-PWR-R3"
DRY = REAL + "-DRY"
INJECT = {"delayed": (1, "delayed_low", 1), "stuck": (2, "persistent_high", 31),
          "rebound": (3, "rebound", 4)}
FIELDS = set("""id state GPIO1 GPIO2 fault reason ms start_us off_us high_read low_read at_us
beats valid invalid seq missing gap_us rx cmds malformed service_us backlog peak reject weight_us
tx_fail tx_us lost trunc log_drop rx_stack tx_stack heap_min quiet rail requested_level output_latch
input_level input_enable output_enable gpio_function gpio_matrix_output gpio_hold drive_strength
gpio2_mode config_ok raw_in raw_out raw_oe mux1 route1 pin1 mux2 route2 hold pwc rtc_valid rtc1 rtc2
off_applied low_now trigger result pending inject samples first_input first_latch first_physical
input_bits latch_bits first_us anomaly_us first_low_us first_low_n last_us rebound retries extra_off pre_fault""".split())


def parse(line, target):
    m = re.fullmatch(r"@R2 (\S+) (\w+)((?: [a-z0-9_A-Z]+=[a-zA-Z0-9_/]+)+) #", line)
    if not m or m[1] != target:
        raise ValueError("Bad frame or wrong R3 profile")
    pairs = [item.split("=") for item in m[3].split()]
    fields = dict(pairs)
    if len(fields) != len(pairs) or fields.keys() != FIELDS:
        raise ValueError("Missing, duplicate or unknown field")
    for k in FIELDS - {"state", "GPIO2", "reason", "rail", "gpio2_mode", "trigger", "result"}:
        fields[k] = int(fields[k])
    return dict(event=m[2], **fields)


def unsafe(f, target):
    expected = int(target == REAL and f["state"] == "on")
    return (f["fault"] or f["state"] not in ("off", "armed", "on") or
            f["GPIO2"] != "input/0" or f["gpio2_mode"] != "input_pd" or not f["config_ok"] or
            any(f[k] != expected for k in ("requested_level", "input_level", "output_latch", "GPIO1")))


class Client(base.Client):
    def __init__(self, port, log, target):
        self.target = target
        self.inhibit = False
        self.diagnostics = []
        # Use the matching R2 scheduler role. Wire identity is validated against R3 only.
        super().__init__(port, log, base.DRY if target == DRY else base.REAL)

    def receive(self):
        pending = bytearray()
        try:
            while not self.stop.is_set():
                pending.extend(self.port.read(512))
                while b"\n" in pending:
                    part, _, pending = pending.partition(b"\n")
                    line = part.decode("utf-8", "replace").rstrip("\r")
                    if line:
                        self.record("RX " + line)
                    if "@R2" in line:
                        f = parse(line, self.target)
                        if unsafe(f, self.target):
                            self.inhibit = True
                        self.frames.put_nowait(f)
                if len(pending) > 4096:
                    raise RuntimeError("Unterminated USB frame")
        except Exception as exc:
            self.error = exc
        finally:
            if pending:
                self.record("PARTIAL " + repr(bytes(pending)))

    def send(self, command, planned=None):
        safe = command in ("STOP", self.prefix+"status", self.prefix+"off", self.prefix+"stop")
        if not safe and (self.inhibit or self.error or self.timeouts):
            raise RuntimeError("Further authorization and beats inhibited")
        return super().send(command, planned)

    def next(self, until):
        f = super().next(until)
        if f:
            self.diagnostics.append(f)
        return f

    def query(self, settle=True):
        for _ in range(4):
            self.send(self.prefix+"status")
            f = self.wait("status")
            if not settle or not f["pending"]:
                return f
            time.sleep(.06)
        raise TimeoutError("Incomplete diagnostic samples")

    def stop_capture(self):
        self.send("STOP")
        ack = None
        try:
            ack = self.wait("off")
        finally:
            final = self.query()
        if not ack["off_applied"] or final["id"] != ack["id"]:
            raise RuntimeError("Missing or mismatched off execution record")
        return ack, final

    def cleanup(self):
        try:
            ack, final = self.stop_capture()
            return bool(ack["low_now"] and final["state"] == "off" and not self.inhibit)
        except Exception as exc:
            self.record(f"STOP unconfirmed {exc!r}")
            return False

    def inject(self, mode):
        if self.target != DRY or self.query()["state"] != "off" or self.inhibit:
            raise RuntimeError("DRY not ready")
        ident = secrets.randbelow(4294967295)+1
        self.send(f"usb bench start 1000 {ident}\nusb bench inject {mode}\nSTOP")
        initial = self.wait("off", ident)
        ack, f = self.stop_capture()
        ok = (initial["off_applied"] and f["id"] == ident and f["state"] == "fault" and f["fault"]
              and f["reason"] == "gpio_readback_fault" and f["trigger"] == "manual_stop"
              and f["samples"] == 5 and f["anomaly_us"] and f["low_now"] and f["config_ok"]
              and not any(f[k] for k in ("GPIO1","first_physical","output_latch","latch_bits","retries"))
              and (f["inject"],f["result"],f["input_bits"]) == INJECT[mode]
              and all(initial[k] == ack[k] == f[k] for k in ("first_us","first_input","first_latch")))
        self.report.append(dict(mode=mode, board=f, ok=bool(ok)))
        if not ok:
            raise RuntimeError("Unexpected injection trace")


def run(port, log, mode, summary, ask=input):
    c = Client(port, log, REAL if mode == "manual" else DRY)
    aborted = False
    try:
        if mode == "manual":
            c.manual(ask)
            if c.diagnostics[-1]["pending"]:
                c.query()
        elif mode == "status":
            c.query()
        elif mode == "stop":
            c.stop_capture()
        elif mode in INJECT:
            c.inject(mode)
        else:
            modes = ("full",)*3+("low",) if mode=="suite" else base.FAULTS if mode=="faults" else (mode,)
            for trial in modes:
                c.dry(trial, 60000 if trial in base.NORMAL else 1200)
                f = c.query()
                if c.inhibit or f["samples"] != 5 or f["result"] != "immediate_low":
                    raise RuntimeError("Unexpected readback")
    except BaseException as exc:
        aborted = True
        summary["abort"] = repr(exc)
        c.record(f"ABORT {exc!r}")
        raise
    finally:
        summary.update(results=c.report, diagnostics=c.diagnostics, write_timeouts=c.timeouts,
                       inhibit=bool(c.inhibit), rail="unknown")
        c.close(aborted)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry", choices=("status","stop","suite","full","low","faults",*INJECT))
    group.add_argument("--manual", action="store_true")
    opts = p.parse_args()
    mode = opts.dry or "manual"
    name = datetime.now().strftime(REAL+"-%Y%m%d-%H%M%S-%f")
    summary = dict(port=opts.port,mode=mode,completed=False)
    print("Saving",name,"Capture only. Rail voltage and physical shutdown unknown.")
    try:
        with serial.Serial(baudrate=115200,timeout=.01,write_timeout=.1,
                           xonxoff=False,rtscts=False,dsrdtr=False) as port:
            port.dtr = port.rts = False
            port.port = opts.port
            port.open()
            with open(name+".log","x",encoding="utf-8") as log:
                run(port,log,mode,summary)
            summary["completed"] = True
    finally:
        with open(name+".json","x",encoding="utf-8") as out:
            json.dump(summary,out,indent=2)
        print(summary)


if __name__ == "__main__":
    main()
