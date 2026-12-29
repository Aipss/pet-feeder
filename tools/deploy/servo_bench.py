"""One supervised USB trial per invocation. No retries or calibration writes."""
import argparse
from datetime import datetime
import re
import time

import serial

STAGES = {
    "B1 DISCONNECTED": (1, 2000),
    "B2 B1_OK_PIN2_CLEAR": (2, 500),
    "B3 B2_OK_UNLOADED": (3, 350),
    "B4 B3_OK_FORWARD": (4, 300),
    "B4 B3_OK_REVERSE": (5, 300),
}


def trial(command):
    parts = command.split(" ")
    label = " ".join(parts[2:4])
    if parts[:2] != ["servo", "arm"] or label not in STAGES:
        raise ValueError("Expected a manual arm command from README.md")
    stage, limit = STAGES[label]
    if len(parts) != (5 if stage == 1 else 6) or not all(
            re.fullmatch("[1-9][0-9]{0,3}", n) for n in parts[4:]):
        raise ValueError("Invalid trial arguments")
    us, ms = (0 if stage == 1 else int(parts[4])), int(parts[-1])
    if not 60 <= ms <= limit or (stage != 1 and not 1300 <= us <= 1700):
        raise ValueError("Outside the bench limits")
    return stage, us, ms


def run(port, log, ask=input):
    def send(cmd):
        port.write((cmd + "\n").encode("ascii"))

    def receive(pattern, seconds, token=None):
        end = time.monotonic() + seconds
        next_beat = 0
        buf = bytearray()
        while time.monotonic() < end:
            if token and time.monotonic() >= next_beat:
                send("servo beat " + token)
                next_beat = time.monotonic() + 0.04
            buf.extend(port.read(256))
            while b"\n" in buf:
                raw, _, buf = buf.partition(b"\n")
                if b"H05-B: " not in raw:
                    continue
                line = raw.decode("ascii", "replace").split("H05-B: ", 1)[1].strip()
                print(line, flush=True)
                print(datetime.now().isoformat(timespec="milliseconds"), line, file=log, flush=True)
                if "state=fault" in line or line.startswith("denied "):
                    raise RuntimeError("Board rejected the request or latched a fault")
                match = re.match(pattern, line)
                if match:
                    return match
            if len(buf) > 4096:
                raise RuntimeError("Missing line terminator")
        raise TimeoutError("No matching response. Verify physical power isolation.")

    command = ask("servo status / servo stop / single servo arm command > ")
    if command in ("servo status", "servo stop"):
        send(command)
        receive(command.split()[1] + " ", 2)
        return
    stage, us, ms = trial(command)
    try:
        send(command)
        reply = receive(rf"accepted state=armed reason=idle EN=0 stage={stage} "
                        rf"us={us} ms={ms} token=([1-9][0-9]*)", 2)
        token = reply.group(1)
        if ask("Verify isolation and conditions. Type GO <token> within 15 s > ") != "GO " + token:
            return
        send("servo go " + token)
        receive(r"end state=off reason=done EN=0 ", ms / 1000 + 0.6, token)
    finally:
        send("servo stop")
        receive(r"stop state=off .* EN=0 ", 2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True)
    args = parser.parse_args()
    name = datetime.now().strftime("H05-B-%Y%m%d-%H%M%S-%f.log")
    with serial.Serial(baudrate=115200, timeout=0.01, write_timeout=0.1) as port:
        port.dtr = port.rts = False
        port.port = args.port
        port.open()
        port.reset_input_buffer()
        print("Saving bench replies to", name)
        with open(name, "x", encoding="utf-8") as log:
            run(port, log)


if __name__ == "__main__":
    main()
