"""R2 USB bench. Only the caller thread writes. Dry trials never send servo commands."""
import argparse
from datetime import datetime
import json
import queue
import re
import secrets
import threading
import time

import serial

REAL = "H05-B1-PWR-R2"
DRY = REAL + "-DRY"
NORMAL = ("full", "low")
FAULTS = ("silent", "stop", "wrong", "duplicate", "late", "queue", "stall")
clock = time.monotonic


def duration(command):
    if command in ("servo power status", "servo power off"):
        return 0
    match = re.fullmatch(r"servo power on ([1-9][0-9]{2,3})", command)
    if not match or int(match[1]) > 2000:
        raise ValueError("Use servo power status / off / on 100..2000")
    return int(match[1])


def parse(line, profile):
    match = re.fullmatch(r"@R2 (\S+) (\w+)((?: [a-z0-9_A-Z]+=[a-zA-Z0-9_/]+)+) #", line)
    if not match or match[1] != profile:
        raise ValueError("Damaged frame or wrong firmware profile")
    pairs = [item.split("=") for item in match[3].split()]
    f = dict(pairs)
    required = "id state GPIO1 GPIO2 fault reason ms start_us off_us high_read low_read at_us beats valid invalid seq missing gap_us rx cmds malformed service_us backlog peak reject weight_us tx_fail tx_us lost trunc log_drop rx_stack tx_stack heap_min quiet rail"
    if len(f) != len(pairs) or set(f) != set(required.split()):
        raise ValueError("Incomplete or duplicate fields")
    for key in f.keys() - {"state", "GPIO2", "reason", "rail"}:
        f[key] = int(f[key])
    if (f["fault"] or f["GPIO2"] != "input/0" or f["state"] not in ("armed", "on", "off")
            or f["GPIO1"] != int(profile == REAL and f["state"] == "on")):
        raise RuntimeError("Unsafe GPIO or latched fault")
    return dict(event=match[2], **f)


class Client:
    def __init__(self, port, log, profile):
        self.port, self.log, self.profile = port, log, profile
        self.prefix = "usb bench " if profile == DRY else "servo power "
        self.frames = queue.Queue(128)
        self.records = queue.Queue(8192)
        self.stop = threading.Event()
        self.error = None
        self.timeouts = 0
        self.report = []
        self.writer = threading.Thread(target=self.save, daemon=True)
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.writer.start()
        self.reader.start()

    def record(self, text):
        try:
            self.records.put_nowait(f"{clock():.6f} {text}")
        except queue.Full:
            self.error = RuntimeError("Log overflow")

    def save(self):
        try:
            while True:
                item = self.records.get()
                if item is None:
                    return
                print(item, file=self.log, flush=True)
        except Exception as exc:
            self.error = exc

    def close(self, aborted=False):
        self.stop.set()
        self.reader.join(1)
        self.records.put(None, timeout=1)
        self.writer.join(2)
        if self.writer.is_alive() or self.reader.is_alive():
            raise RuntimeError("Incomplete capture")
        if self.error and not aborted:
            raise self.error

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
                        self.frames.put_nowait(parse(line, self.profile))
                if len(pending) > 4096:
                    raise RuntimeError("Unterminated USB frame")
        except Exception as exc:
            self.error = exc
        finally:
            if pending:
                self.record("PARTIAL " + repr(bytes(pending)))

    def send(self, command, planned=None):
        data = (command + "\n").encode("ascii")
        start = clock()
        result = "ok"
        try:
            if self.port.write(data) != len(data):
                raise OSError("Short write")
        except BaseException as exc:
            self.timeouts += isinstance(exc, serial.SerialTimeoutException)
            result = f"failed {type(exc).__name__} {exc}"
            raise
        finally:
            self.record(f"TX {command!r} {result} plan={planned or start:.6f} "
                        f"actual={start:.6f} write_ms={(clock()-start)*1000:.3f}")
        return start

    def next(self, until):
        if self.error:
            raise self.error
        try:
            return self.frames.get(timeout=max(0, min(.04, until-clock())))
        except queue.Empty:
            return None

    def wait(self, event, ident=None):
        end = clock()+2
        while clock() < end:
            f = self.next(end)
            if f and f["event"] == event and (ident is None or ident == f["id"]):
                return f
            if f and f["event"] in ("denied", "busy", "full"):
                raise RuntimeError(f)
        raise TimeoutError("Missing " + event)

    def cleanup(self):
        # One best-effort STOP, even if the original write or reader failed.
        try:
            self.send(self.prefix + ("stop" if self.profile == DRY else "off"))
            if self.wait("off")["state"] != "off":
                raise RuntimeError("Unsafe state")
        except Exception as exc:
            self.record(f"STOP unconfirmed {exc!r}")
            return False
        return True

    def monitor(self, mode, ms, ident, start):
        limit = start + ms/1000
        due = start + .04
        seq = 0
        enabled = False
        while clock() < limit + .8:
            f = self.next(min(due, limit+.8))
            if f:
                if f["event"] in ("denied", "busy"):
                    raise RuntimeError(f)
                if f["id"] != ident:
                    continue
                if f["event"] == "enabled":
                    enabled = f["state"] == "on" and f["ms"] == ms
                if f["event"] in ("end", "off"):
                    if not enabled or f["state"] != "off" or not f["low_read"]:
                        raise RuntimeError(f)
                    return f, seq
            now = clock()
            if not enabled and now-start >= .5:
                raise TimeoutError("No enabled frame")
            if now < due:
                continue
            if now >= limit-.018 or (seq and mode in ("silent", "late", "stop", "wrong", "duplicate")):
                due = limit + .8
                continue
            seq += 1
            token = ident
            if mode == "stop":
                self.send("usb bench stop")
            else:
                if mode == "wrong":
                    token = 1 if ident != 1 else 2
                beat = f"{self.prefix}beat {token} {seq}"
                self.send(beat, due)
                if seq == 1 and mode == "duplicate":
                    self.send(beat)
                if seq == 1 and mode == "queue":
                    self.send(("weight status\n"*12).rstrip())
                if seq == 1 and mode == "stall":
                    self.send("usb bench stall\n" + ("usb bench status\n"*10).rstrip())
            due += .04
            if due <= clock():  # never send catch-up bursts
                due = clock()+.04
        raise TimeoutError("No shutdown frame")

    def dry(self, mode, ms):
        if self.profile != DRY or mode not in NORMAL + FAULTS + ("disconnect",):
            raise ValueError(mode)
        self.send("usb bench status")
        before = self.wait("status")
        if before["state"] != "off":
            raise RuntimeError("Dry bench already active")
        ident = secrets.randbelow(4294967295)+1
        try:
            start = self.send(f"usb bench start {ms} {ident}" +
                              ("\nusb bench quiet" if mode == "low" else ""))
            end, seq = self.monitor(mode, ms, ident, start)
            if mode == "late":
                self.send(f"usb bench beat {ident} {seq+1}")
                self.send("usb bench status")
                end = self.wait("status", ident)
        except BaseException:
            self.cleanup()
            raise
        expected = dict(silent="heartbeat_timeout", late="heartbeat_timeout", stop="manual_stop",
                        wrong="invalid_request", duplicate="invalid_request",
                        disconnect="usb_disconnected").get(mode, "deadline")
        ok = end["reason"] == expected and end["state"] == "off" and end["ms"] == ms
        if expected == "deadline":
            ok &= (seq > 0 and end["valid"] == end["seq"] == end["beats"] == seq
                   and end["missing"] == end["invalid"] == 0 and end["gap_us"] <= 90000
                   and end["off_us"]-end["start_us"] >= ms*1000
                   and end["off_us"]-end["start_us"] < ms*1000+90000)
        if mode in NORMAL:
            ok &= (end["quiet"] == int(mode == "low") and
                   all(end[k] == before[k] for k in ("tx_fail","lost","trunc","malformed")))
        if mode in ("late", "duplicate", "wrong"):
            ok &= end["invalid"] == 1
        if mode == "queue":
            ok &= end["reject"] > before["reject"] and end["peak"] == 4
        if mode == "stall":
            ok &= end["lost"] > before["lost"]
        self.report.append(dict(mode=mode, sent=0 if mode == "stop" else seq+int(mode in ("late", "duplicate")), before=before, board=end, ok=ok))
        if not ok:
            raise RuntimeError(f"Failed {mode}: {end}")

    def manual(self, ask):
        if self.profile != REAL:
            raise ValueError("Wrong profile")
        cmd = ask("servo power status / off / on <ms> (full command) > ")
        ms = duration(cmd)
        if not ms:
            self.send(cmd)
            print(self.wait(cmd.split()[-1]))
            return
        self.send("servo power status")
        if self.wait("status")["state"] != "off":
            raise RuntimeError("Already active")
        try:
            self.send(cmd)
            f = self.wait("challenge")
            token = f["id"]
            if not token or f["state"] != "armed" or f["ms"] != ms:
                raise RuntimeError(f)
            expected = f"GO {token}"
            if ask(f"Verify servo disconnected. Type {expected} once within 15 s > ") == expected:
                start = self.send(self.prefix + expected)
                end, _ = self.monitor("manual", ms, token, start)
                if end["reason"] != "deadline" or not end["high_read"] or not end["off_us"]:
                    raise RuntimeError(end)
                self.report.append(dict(mode="manual", board=end))
        except BaseException:
            self.cleanup()
            raise
        if not self.cleanup():
            raise RuntimeError("Off unconfirmed")


def run(port, log, ask=input, mode="manual", summary=None):
    client = Client(port, log, REAL if mode == "manual" else DRY)
    aborted = False
    try:
        if mode == "manual":
            client.manual(ask)
        elif mode == "status":
            client.send("usb bench status")
            client.report.append(client.wait("status"))
        else:
            modes = ("full",)*3+("low",) if mode == "suite" else FAULTS if mode == "faults" else (mode,)
            for trial in modes:
                client.dry(trial, 60000 if trial in NORMAL + ("disconnect",) else 1200)
    except BaseException as exc:
        aborted = True
        client.record(f"ABORT {exc!r}")
        if summary is not None:
            summary["abort"] = repr(exc)
        raise
    finally:
        if summary is not None:
            summary.update(results=client.report, write_timeouts=client.timeouts)
        client.close(aborted)
    return client.report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry", choices=("suite", "status", "faults", "disconnect")+NORMAL+FAULTS)
    group.add_argument("--manual", action="store_true")
    args = parser.parse_args()
    name = datetime.now().strftime("H05-B1-PWR-R2-%Y%m%d-%H%M%S-%f")
    summary = dict(port=args.port, mode=args.dry or "manual", completed=False)
    print("Saving", name, "GPIO readback cannot confirm rail voltage.")
    try:
        with serial.Serial(baudrate=115200, timeout=.01, write_timeout=.1,
                           xonxoff=False, rtscts=False, dsrdtr=False) as port:
            port.dtr = port.rts = False
            port.port = args.port
            port.open()
            with open(name+".log", "x", encoding="utf-8") as log:
                run(port, log, mode=summary["mode"], summary=summary)
            summary["completed"] = True
    finally:
        with open(name+".json", "x", encoding="utf-8") as report:
            json.dump(summary, report, indent=2)
        print(summary)


if __name__ == "__main__":
    main()
