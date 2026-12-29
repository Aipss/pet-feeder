"""Windows release entry point. No action without an explicit subcommand."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import time
import re
import sys

ROOT = Path(__file__).resolve().parent
PORT = "COM17"
NAME = "H05-B1-PWR-R3"
RELEASE = NAME + "-500MS-ONCE-CLIENT2"
PREVIOUS = "faf6e022435015789ceddc527474952582256b0a02038da8193994bc38ae4969"
ELF = "2990a0649245a2395be67f5f8df83472cd1cbfd7d868993a5692285c03d41350"
SEALED = "dd541e7b03211aa559e063a5dea98d0439d1d3d18a20bac5f5c1dbdfda95832f"
IMAGES = (
    ("0x0", "bootloader.bin", 22272, "15c58e07fe33f0fc478f3589fc2003ae07a7f6ee7e3f3507590498a54d62b43a"),
    ("0x9000", "partition-table.bin", 3072, "0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e"),
    ("0x10000", "petfeeder.bin", 2989520, "d1540c4d9080ad09b36eef822b4d3437259a4ac646dc2adc59df529e5328b4fe"),
)
CLIENT = {
    "client/power.py": "228de95c3e3dcbf018a42ca9a542eb4d5ff6d2f6014b3b5f372d3249e33cb24e",
    "client/r2_transport.py": "fc11602099da20516cc80218b7edc31a99ac1a40ab9da01c8eb3060b33aa678d",
}


def verify():
    expected = CLIENT
    files = set(expected) | {"b1.py","README.md","manifest.json","pad-map.pdf","measurements.csv",
                             "review.md","tests.txt","changes.diff"}
    sums = (ROOT/"SHA256SUMS").read_text(encoding="ascii").splitlines()
    entries = dict(line.split("  ", 1)[::-1] for line in sums)
    if set(entries) != files or len(sums) != len(files):
        raise ValueError("Incomplete or unexpected file list")
    for name,digest in entries.items():
        if sha256((ROOT/name).read_bytes()).hexdigest() != digest or expected.get(name,digest) != digest:
            raise ValueError("Integrity failure: "+name)
    m = json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))
    if (m["profile"] != "Deploy-SAFE-"+NAME or m["release"] != RELEASE or m["client_only"] is not True or m["previous_zip_sha256"] != PREVIOUS
            or m["source_zip_sha256"] != SEALED or m["elf_sha256"] != ELF
            or (m["chip"],m["mode"],m["freq"],m["size"]) != ("esp32s3","dio","80m","16MB")
            or m["window_ms"] != 500 or m["attempts"] != 1 or m["port"] != PORT
            or sorted((i["offset"],i["file"],i["bytes"],i["sha256"]) for i in m["reference_images"]) != sorted(IMAGES)
):
        raise ValueError("Wrong image or release manifest")
    print("Verified",RELEASE,"ELF",ELF)


class Attempt:
    """Observe the original client's actual writes without resending any data."""
    def __init__(self, port, summary, stamp):
        self.read = port.read
        self.port = port
        self.s = summary
        self.stamp = stamp
        self.arm = None
        self.authorized = False
        self.first = True
        summary.update(input_status="NOT_ENTERED", go="GO_NOT_SENT", rail="unknown")

    def write(self, data):
        if data == b"servo power on 500\n":
            if self.arm is not None:
                raise RuntimeError("Repeated arm")
            self.arm = time.monotonic()
        go = data.startswith(b"servo power GO ")
        if go:
            if not self.authorized or self.s["go"] != "GO_NOT_SENT":
                raise RuntimeError("No fresh manual authorization")
            self.check_time()
            self.s["go"] = "GO_WRITE_UNCERTAIN"
        n = self.port.write(data)
        if go and n == len(data):
            self.s["go"] = "GO_SENT_BUT_UNCONFIRMED"
        return n

    def check_time(self):
        if self.arm is None or time.monotonic() - self.arm >= 15:
            self.s["input_status"] = "AUTHORIZATION_TIMEOUT"
            raise RuntimeError("Authorization expired. GO was not sent.")

    def ask(self, prompt):
        if not sys.stdin.isatty():
            raise RuntimeError("Interactive confirmation required")
        first = self.first
        self.first = False
        if first:
            prompt = "Check isolation, disconnected MG996R and voltages. Type servo power on 500 > "
            expected = "servo power on 500"
        else:
            # Fail closed if the pinned transport changes its prompt.
            match = re.fullmatch(r"Verify servo disconnected\. Type (GO [1-9][0-9]*) once within 15 s > ", prompt)
            if not match or self.authorized:
                raise RuntimeError("Unexpected challenge")
            expected = match[1]
            self.check_time()
        try:
            raw = input(prompt)
        except (KeyboardInterrupt, EOFError):
            self.s["input_status"] = "INPUT_CANCELLED"
            raise
        clean = raw.strip(" \t")
        self.s["initial_trimmed" if first else "authorization_trimmed"] = raw != clean
        if not first:
            self.check_time()
        if clean != expected:
            self.s["input_status"] = "INITIAL_COMMAND_MISMATCH" if first else "AUTHORIZATION_MISMATCH"
            raise RuntimeError("Initial command mismatch. GO was not sent." if first else
                               "Authorization mismatch. GO was not sent.")
        if first:
            with (ROOT/"B1-500.used").open("x",encoding="ascii") as f:
                f.write(self.stamp+"\n")
            self.s["input_status"] = "INITIAL_MATCH"
        else:
            self.authorized = True
            self.s["input_status"] = "AUTHORIZATION_MATCH"
        return clean

    def finish(self):
        s = self.s
        frames = s.get("diagnostics", [])
        token = next((f["id"] for f in frames if f["event"]=="challenge"), None)
        related = [f for f in frames if f["id"] == token]
        enabled = any(f["event"]=="enabled" and f["state"]=="on" and f["ms"]==500 for f in related)
        if enabled and s["go"] == "GO_SENT_BUT_UNCONFIRMED":
            s["go"] = "ENABLE_CONFIRMED"
        s["enabled_frame"] = enabled
        s["end_frame"] = any(f["event"]=="end" for f in related)
        ack = any(f["event"]=="off" and f["off_applied"] and f["low_now"] for f in related)
        settled = ack and related[-1]["event"]=="status" and related[-1]["state"]=="off" and all(
            not related[-1][k] for k in ("pending","fault","input_level","output_latch"))
        s["shutdown"] = ("SOFTWARE_OFF_REPORTED" if settled else
                         "SHUTDOWN_UNCONFIRMED" if self.arm is not None else "NOT_REQUESTED")
        s["uncertain"] = bool(s["go"] in ("GO_WRITE_UNCERTAIN","GO_SENT_BUT_UNCONFIRMED")
                              or (enabled and not s["end_frame"]) or s.get("write_timeouts")
                              or (self.arm is not None and not settled))
        s["outcome"] = ("COMPLETED" if s["completed"] else "ENABLE_ABORTED" if enabled else
                        "UNCERTAIN" if s["go"] != "GO_NOT_SENT" or self.arm is not None and not settled
                        else s["input_status"])
        if not s["completed"]:
            print(s["input_status"], s["go"], s["shutdown"], s["outcome"])
            print("No retry permitted. Isolate actuator power immediately. Rail unknown.")


def check_once(summary):
    """Check software evidence only, after the original client's STOP and final query."""
    frames = summary["diagnostics"]
    if len(summary["results"]) != 1 or not frames or summary["inhibit"] or summary["write_timeouts"]:
        raise RuntimeError("Attempt aborted or incomplete. Isolate power. Do not retry.")
    end = summary["results"][0]["board"]
    last = frames[-1]
    ack = any(f["event"] == "off" and f["id"] == end["id"] and f["off_applied"]
              and f["low_now"] for f in frames)
    if not (end["event"] == "end" and ack and last["event"] == "status" and last["id"] == end["id"] != 0
            and last["state"] == "off" and last["ms"] == 500 and last["reason"] == "deadline"
            and last["result"] == "immediate_low" and last["samples"] == 5
            and last["low_now"] and last["config_ok"] and last["high_read"]
            and last["valid"] == last["seq"] == last["beats"] > 0
            and not any(last[k] for k in ("pending","fault","first_input","first_latch","rebound",
                                          "retries","invalid","missing","input_bits","latch_bits"))):
        raise RuntimeError("Unexpected capture. Isolate power. Do not retry.")


def capture(action):
    import serial
    sys.path.insert(0,str(ROOT/"client"))
    import power
    stamp = datetime.now().strftime(NAME+"-%Y%m%d-%H%M%S-%f")
    folder = ROOT/"logs"
    folder.mkdir(exist_ok=True)
    summary = dict(port=PORT,mode="manual",action=action,completed=False,rail="unknown")
    attempt = None
    print("Capture:",folder/stamp," Rail voltage unknown. Physical isolation takes priority.")
    try:
        with (folder/(stamp+".log")).open("x",encoding="utf-8") as log:
            with serial.Serial(baudrate=115200,timeout=.01,write_timeout=.1,
                               xonxoff=False,rtscts=False,dsrdtr=False) as port:
                port.dtr = port.rts = False
                port.port = PORT
                port.open()
                if action == "once":
                    attempt = Attempt(port,summary,stamp)
                    power.run(attempt,log,"manual",summary,attempt.ask)
                else:
                    power.run(port,log,"manual",summary,lambda _: "servo power "+action)
        if action == "once":
            check_once(summary)
        summary["completed"] = True
    except BaseException as exc:
        summary.setdefault("abort",repr(exc))
        raise
    finally:
        if attempt:
            attempt.finish()
        with (folder/(stamp+".json")).open("x",encoding="utf-8") as out:
            json.dump(summary,out,indent=2)
        if attempt:
            with (folder/(stamp+".log")).open("a",encoding="utf-8") as log:
                print("CLIENT2", *(f"{k}={summary[k]}" for k in
                      ("input_status","go","end_frame","shutdown","uncertain","outcome","rail")),file=log)
        print(summary)
        print("STOP. Keep the servo disconnected. Check external voltage and retain all evidence.")


def main():
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("action",choices=("verify","status","once","off"))
    p.add_argument("--port",required=True,choices=(PORT,))
    a=p.parse_args()
    verify()
    if a.action=="verify":
        return
    if a.action == "once" and (ROOT/"B1-500.used").exists():
        raise SystemExit("Attempt already claimed. Status and off only.")
    capture(a.action)


if __name__=="__main__":
    main()
