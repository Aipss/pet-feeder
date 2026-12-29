"""Interactive H04-B client. Use ESP-IDF Python with pyserial."""
import argparse
from datetime import datetime
import queue
import re
import threading
import time

import serial


def encode(line):
    if not re.fullmatch(r"weight (status|(hopper|bowl) (status|tare|calibrate [0-9]+(?:\.[0-9]+)?|clear CONFIRM))", line):
        raise ValueError("Use weight status or weight hopper|bowl status|tare|calibrate GRAMS|clear CONFIRM")
    if len(line) > 63:
        raise ValueError("Command too long")
    return (line + "\n").encode("ascii")


def run(port, log):
    replies = queue.Queue(maxsize=32)
    stop = threading.Event()

    def receive():
        try:
            while not stop.is_set():
                data = port.read_until(b"\n", 1024)
                if not data:
                    continue
                log.write(data)
                log.flush()
                line = data.decode("utf-8", "replace").strip()
                if re.search(r"weighing: (STATUS|PARAM|OK|FAIL|REJECT) ", line):
                    replies.put_nowait(line)
        except (OSError, queue.Full) as exc:
            print("Capture stopped:", exc)
            stop.set()

    reader = threading.Thread(target=receive, daemon=True)
    reader.start()
    print("All serial output is logged. Type weight status first. Type exit to close.")
    try:
        while not stop.is_set():
            line = input("F> ").strip()
            if line == "exit" or stop.is_set():
                break
            try:
                payload = encode(line)
            except ValueError as exc:
                print(exc)
                continue
            if port.write(payload) != len(payload):
                raise OSError("Incomplete write")
            remaining = 2 if line == "weight status" else 1
            deadline = time.monotonic() + 8
            while remaining:
                try:
                    reply = replies.get(timeout=max(0, deadline - time.monotonic()))
                except queue.Empty:
                    print("No confirmed reply. Check log and reconnect for status before retrying.")
                    return
                print(reply)
                if re.search(r"weighing: (REJECT|FAIL) ", reply):
                    break
                if "weighing: STATUS " not in reply:
                    remaining -= 1
    finally:
        stop.set()
        reader.join(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default="COM17")
    args = parser.parse_args()
    name = datetime.now().strftime("H04-F-%Y%m%d-%H%M%S-%f.log")
    with serial.Serial(baudrate=115200, timeout=0.5, write_timeout=2) as port:
        port.dtr = port.rts = False
        port.port = args.port
        port.open()
        with open(name, "xb") as log:
            print("Saving", name)
            run(port, log)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        pass
