"""Receive and validate PetFeeder USB JPEG packets without a GUI."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys
import time

import cv2
import serial


from protocol import Framer, MEMORY_FIELDS, decode_packet, require


def run(args):
    framer = Framer()
    counts = Counter()
    errors = Counter()
    memory = {}
    first = last = None
    previous = None
    boot_id = None
    started = time.monotonic()
    deadline = started + args.timeout
    serial_error = None
    try:
        with serial.Serial(args.port, 115200, timeout=0.1, exclusive=True) as port:
            while counts["valid"] < args.frames and time.monotonic() < deadline:
                data = port.read(min(port.in_waiting or 1, 8192))
                for packet in framer.feed(data):
                    if time.monotonic() >= deadline:
                        break
                    try:
                        require(packet is not None, "oversized packet")
                        meta, jpeg = decode_packet(packet)
                    except (ValueError, OverflowError, RecursionError, cv2.error) as exc:
                        counts["damaged"] += 1
                        errors[type(exc).__name__ + ": " + str(exc)[:120]] += 1
                        continue
                    received = time.monotonic()
                    if first is None:
                        first = received
                    last = received
                    frame = meta["frame"]
                    if boot_id is not None and boot_id != meta["boot_id"]:
                        counts["restarts"] += 1
                        previous = None
                    boot_id = meta["boot_id"]
                    if previous is not None:
                        step = (frame - previous) & 0xFFFFFFFF
                        if 0 < step < 0x80000000:
                            counts["missing"] += step - 1
                        else:
                            counts["nonmonotonic"] += 1
                    previous = frame
                    counts["valid"] += 1
                    empty = not meta["detections"]
                    counts["empty"] += empty
                    for item in meta["detections"]:
                        counts[item["class"] + "_boxes"] += 1
                    for key in MEMORY_FIELDS:
                        value = meta[key]
                        lo, hi = memory.get(key, (value, value))
                        memory[key] = [min(lo, value), max(hi, value)]
                    if args.output and (counts["valid"] <= args.samples
                                        or (empty and counts["empty"] == 1 and args.samples)):
                        stem = args.output / f'{counts["valid"]:03d}_{boot_id:08x}_{frame:010d}'
                        stem.with_suffix(".jpg").write_bytes(jpeg)
                        stem.with_suffix(".json").write_text(
                            json.dumps(meta, indent=2) + "\n", encoding="utf-8")
                    if counts["valid"] >= args.frames:
                        break
    except serial.SerialException as exc:
        serial_error = str(exc)

    summary = {
        **{key: counts[key] for key in ("valid", "damaged", "missing", "nonmonotonic",
                                        "restarts", "empty", "cat_boxes", "dog_boxes")},
        "elapsed_s": round(time.monotonic() - started, 3),
        "fps": round((counts["valid"] - 1) / (last - first), 3)
        if first is not None and last > first else 0,
        "last_boot_id": boot_id,
        "last_frame": previous,
        "memory_bytes_min_max": memory,
        "packet_errors": dict(errors),
        "serial_error": serial_error,
    }
    print(json.dumps(summary, indent=2))
    return int(counts["valid"] < args.frames or counts["restarts"] > 0
               or counts["nonmonotonic"] > 0 or serial_error is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--frames", type=int, default=30)
    parser.add_argument("--timeout", type=float, default=90)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--samples", type=int, default=3)
    args = parser.parse_args()
    if args.frames < 1 or not math.isfinite(args.timeout) or args.timeout <= 0 or args.samples < 0:
        parser.error("use positive --frames and --timeout, and nonnegative --samples")
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        return run(args)
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
