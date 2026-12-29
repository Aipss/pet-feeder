"""Windows release entry point. No action without an explicit subcommand."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PORT = "COM17"
NAME = "H05-B1-PWR-R3"
RELEASE = NAME + "-500MS-ONCE"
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
    expected = {file: digest for _,file,_,digest in IMAGES}
    expected.update(CLIENT)
    files = set(expected) | {"b1.py","flash.ps1","README.md","manifest.json","pad-map.pdf","measurements.csv"}
    sums = (ROOT/"SHA256SUMS").read_text(encoding="ascii").splitlines()
    entries = dict(line.split("  ", 1)[::-1] for line in sums)
    if set(entries) != files or len(sums) != len(files):
        raise ValueError("Incomplete or unexpected file list")
    for name,digest in entries.items():
        if sha256((ROOT/name).read_bytes()).hexdigest() != digest or expected.get(name,digest) != digest:
            raise ValueError("Integrity failure: "+name)
    m = json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))
    if (m["profile"] != "Deploy-SAFE-"+NAME or m["release"] != RELEASE or m["sealed"] is not False
            or m["source_zip_sha256"] != SEALED or m["elf_sha256"] != ELF
            or (m["chip"],m["mode"],m["freq"],m["size"]) != ("esp32s3","dio","80m","16MB")
            or m["window_ms"] != 500 or m["attempts"] != 1 or m["port"] != PORT
            or sorted((i["offset"],i["file"],i["bytes"],i["sha256"]) for i in m["images"]) != sorted(IMAGES)
            or (ROOT/"petfeeder.bin").read_bytes()[176:208].hex() != ELF):
        raise ValueError("Wrong image or release manifest")
    print("Verified",RELEASE,"ELF",ELF)


def flash_command(major):
    if major not in (4,5):
        raise ValueError("Use ESP-IDF Python with esptool 4 or 5")
    command = [sys.executable,"-m","esptool","--chip","esp32s3","--port",PORT,"--baud","460800"]
    opts = ["write-flash","--flash-mode","dio","--flash-freq","80m","--flash-size","16MB"]
    if major == 4:
        opts = [s[:2]+s[2:].replace("-","_") for s in opts]
    return command+opts+[arg for offset,file,_,_ in IMAGES for arg in (offset,str(ROOT/file))]


def flash():
    from importlib.metadata import version
    cmd = flash_command(int(version("esptool").split(".")[0]))
    print("FLASH ONLY. Check board identity, exclusive COM17, disconnected servo and isolated actuator supply.")
    if not sys.stdin.isatty() or input("Type FLASH R3 COM17 to confirm reset and flash > ") != "FLASH R3 COM17":
        raise SystemExit("Cancelled")
    verify()
    subprocess.run(cmd,check=True)
    print("Flash command completed. Stop here and verify boot, GPIO and voltages separately.")


def manual_input(action, stamp):
    first = True

    def ask(prompt):
        nonlocal first
        if first:
            first = False
            if action in ("status","off"):
                return "servo power "+action
            if action != "once" or not sys.stdin.isatty():
                raise RuntimeError("Interactive confirmation required")
            print("MG996R disconnected. Check physical cutoff, status, static voltages and recording.")
            cmd = input("Type servo power on 500 for ONE unloaded attempt > ")
            if cmd != "servo power on 500":
                raise RuntimeError("Cancelled before arm")
            # Claim this directory's one attempt before sending the arm request.
            with (ROOT/"B1-500.used").open("x",encoding="ascii") as f:
                f.write(stamp+"\n")
            return cmd
        if action != "once" or not sys.stdin.isatty():
            raise RuntimeError("Unexpected challenge")
        return input(prompt)  # original R3 client checks the exact GO token
    return ask


def check_once(summary):
    """Check software evidence only, after the original client's STOP and final query."""
    frames = summary["diagnostics"]
    if len(summary["results"]) != 1 or not frames or summary["inhibit"] or summary["write_timeouts"]:
        raise RuntimeError("Attempt aborted or incomplete. Isolate power. Do not retry.")
    end = summary["results"][0]["board"]
    last = frames[-1]
    ack = any(f["event"] == "off" and f["id"] == end["id"] and f["off_applied"]
              and f["low_now"] for f in frames)
    if not (ack and last["event"] == "status" and last["id"] == end["id"] != 0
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
    print("Capture:",folder/stamp," Rail voltage unknown. Physical isolation takes priority.")
    try:
        with (folder/(stamp+".log")).open("x",encoding="utf-8") as log:
            with serial.Serial(baudrate=115200,timeout=.01,write_timeout=.1,
                               xonxoff=False,rtscts=False,dsrdtr=False) as port:
                port.dtr = port.rts = False
                port.port = PORT
                port.open()
                power.run(port,log,"manual",summary,manual_input(action,stamp))
        if action == "once":
            check_once(summary)
        summary["completed"] = True
    except BaseException as exc:
        summary.setdefault("abort",repr(exc))
        raise
    finally:
        with (folder/(stamp+".json")).open("x",encoding="utf-8") as out:
            json.dump(summary,out,indent=2)
        print(summary)
        print("STOP. Keep the servo disconnected. Check external voltage and retain all evidence.")


def main():
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("action",choices=("verify","flash","status","once","off"))
    p.add_argument("--port",required=True,choices=(PORT,))
    a=p.parse_args()
    verify()
    if a.action=="verify":
        return
    if a.action in ("flash","once") and (ROOT/"B1-500.used").exists():
        raise SystemExit("Attempt already claimed. Status and off only.")
    if a.action=="flash":
        flash()
    else:
        capture(a.action)


if __name__=="__main__":
    main()
