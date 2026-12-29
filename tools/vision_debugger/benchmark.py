"""Run a bounded PetFeeder USB benchmark and write local JSON evidence."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
from tempfile import mkdtemp
import time

import cv2
import numpy as np
import serial

from protocol import Framer, MEMORY_FIELDS, PREFIX, PacketError, decode_packet

TIMINGS = ("capture_ms", "jpeg_decode_ms", "cat_ms", "dog_ms", "pipeline_ms", "usb_tx_ms")
ERRORS = ("invalid_json", "invalid_base64", "jpeg_decode_failed", "size_mismatch",
          "truncated", "oversized", "invalid_metadata")
MASK = 0xFFFFFFFF


def distribution(values):
    if not values:
        return None
    p50, p95, p99 = np.percentile(values, [50, 95, 99])
    return dict(count=len(values), mean=float(np.mean(values)), min=min(values),
                max=max(values), p50=float(p50), p95=float(p95), p99=float(p99))


def packet_error(exc):
    if isinstance(exc, PacketError):
        return exc.category
    if isinstance(exc, json.JSONDecodeError):
        if exc.doc[:exc.pos].lstrip().startswith("{") and (
                exc.pos >= len(exc.doc.rstrip()) or exc.msg == "Unterminated string starting at"):
            return "truncated"
        return "invalid_json"
    if isinstance(exc, (UnicodeError, RecursionError)):
        return "invalid_json"
    if isinstance(exc, cv2.error):
        return "jpeg_decode_failed"
    return "invalid_metadata"


def receive_rate(times):
    return (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 and times[-1] > times[0] else None


class Boot:
    """One observed boot segment with a uint32 sequence unwrapped around its high-water mark."""

    def __init__(self, boot_id):
        self.id = boot_id
        self.high = None
        self.seen = set()
        self.frames = []
        self.forward = []
        self.counts = Counter()
        self.streak = self.longest = 0

    def add(self, row):
        frame = row["frame"]
        offset = 0 if self.high is None else ((frame - self.high + 0x80000000) & MASK) - 0x80000000
        number = frame if self.high is None else self.high + offset
        if number in self.seen:
            order = "duplicate"
        elif self.high is not None and offset <= 0:
            order = "out_of_order"
        else:
            order = "forward"
            self.counts["gap_positions_observed"] += max(0, offset - 1)
            self.streak = self.streak + 1 if offset == 1 else 1
            self.longest = max(self.longest, self.streak)
            self.high = number
            self.forward.append((number, row))
        if order != "forward":
            self.streak = 0
        self.seen.add(number)
        self.counts[order] += 1
        self.frames.append(row)
        return order, number

    def report(self):
        origin = self.forward[0][0]
        missing = self.high - origin + 1 - sum(origin <= seq <= self.high for seq in self.seen)
        times = [row["elapsed_s"] for row in self.frames]
        memory = {}
        for key in MEMORY_FIELDS:
            values = [row[key] for _, row in self.forward]
            offsets = [seq - origin for seq, _ in self.forward]
            window = min(50, len(values) // 2)
            memory[key] = {
                "first": values[0], "last": values[-1], "delta_bytes": values[-1] - values[0],
                "min": min(values), "max": max(values),
                "first_window_median": float(np.median(values[:window])) if window else None,
                "last_window_median": float(np.median(values[-window:])) if window else None,
                "window_frames": window,
                "slope_bytes_per_frame": float(np.polyfit(offsets, values, 1)[0]) if window else None,
            }
        return dict(boot_id=self.id, valid=len(times), unique=len(self.seen),
                    first_frame=self.frames[0]["frame"], last_frame=self.frames[-1]["frame"],
                    highest_frame=self.high & MASK, missing=missing,
                    duplicate=self.counts["duplicate"], out_of_order=self.counts["out_of_order"],
                    gap_positions_observed=self.counts["gap_positions_observed"],
                    longest_in_order_streak=self.longest, fps=receive_rate(times), memory_bytes=memory,
                    timings_ms=timing_stats(self.frames))


def timing_stats(rows):
    return {key: distribution([row[key] for row in rows]) if key in ("cat_ms", "dog_ms")
            else None for key in TIMINGS}


def detection_stats(rows):
    counts = Counter(dict.fromkeys(("empty", "cat_positive", "dog_positive", "both_positive"), 0))
    scores = {"cat": [], "dog": []}
    for row in rows:
        classes = {det["class"] for det in row["detections"]}
        counts["empty"] += not classes
        counts["cat_positive"] += "cat" in classes
        counts["dog_positive"] += "dog" in classes
        counts["both_positive"] += classes == {"cat", "dog"}
        for det in row["detections"]:
            scores[det["class"]].append(det["score"])
    return dict(counts, confidence={label: distribution(values) for label, values in scores.items()})


def run(args, output):
    framer = Framer()
    errors = Counter(dict.fromkeys(ERRORS, 0))
    boots = []
    rows = []
    source = "pty" if Path(args.port).resolve().is_relative_to("/dev/pts") else "serial"
    clock = time.monotonic
    start = clock()
    deadline = start + args.timeout
    progress = start + args.progress_every
    serial_error = None
    reason = "timeout"
    usb_bytes = 0

    with (output / "frames.jsonl").open("x", encoding="utf-8") as frames, (
            output / "events.jsonl").open("x", encoding="utf-8") as events:
        def event(kind, **fields):
            events.write(json.dumps(dict(kind=kind, elapsed_s=clock() - start, **fields)) + "\n")

        try:
            with serial.Serial(args.port, 115200, timeout=0.1, exclusive=True) as port:
                while len(rows) < args.frames and clock() < deadline:
                    try:
                        data = port.read(min(port.in_waiting or 1, 8192))
                    except OSError as exc:
                        raise serial.SerialException(exc.errno, str(exc)) from exc
                    usb_bytes += len(data)
                    for payload in framer.feed(data):
                        if clock() >= deadline:
                            break
                        try:
                            if payload is None:
                                raise PacketError("oversized", "oversized line")
                            meta, jpeg = decode_packet(payload)
                        except (ValueError, cv2.error, OverflowError, RecursionError) as exc:
                            category = packet_error(exc)
                            errors[category] += 1
                            event("invalid_packet", category=category)
                            continue
                        timestamp = clock() - start
                        if not boots or boots[-1].id != meta["boot_id"]:
                            if boots:
                                event("boot_change", previous_boot_id=boots[-1].id, boot_id=meta["boot_id"])
                            boots.append(Boot(meta["boot_id"]))
                        row = dict(meta, elapsed_s=timestamp, boot_segment=len(boots), jpeg_bytes=len(jpeg))
                        order, sequence = boots[-1].add(row)
                        row.update(order=order, sequence_unwrapped=sequence)
                        rows.append(row)
                        frames.write(json.dumps(row) + "\n")
                        if args.sample_every and len(rows) % args.sample_every == 0:
                            stem = output / f"sample_{len(rows):06d}_{meta['boot_id']:08x}_{meta['frame']:010d}"
                            stem.with_suffix(".jpg").write_bytes(jpeg)
                            stem.with_suffix(".json").write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
                        if len(rows) >= args.frames:
                            reason = "target_reached"
                            break
                    if clock() >= progress:
                        print(f"{clock() - start:.1f}s valid={len(rows)}/{args.frames} "
                              f"invalid={errors.total()} boots={len(boots)}", file=sys.stderr, flush=True)
                        frames.flush()
                        events.flush()
                        progress = clock() + args.progress_every
        except serial.SerialException as exc:
            reason = "serial_error"
            serial_error = dict(errno=exc.errno, message=str(exc))
            event(reason, **serial_error)
        except KeyboardInterrupt:
            reason = "interrupted"
            event(reason)
        # End-of-run input may be a frame still in flight. Keep it separate from invalid lines.
        pending = reason != "target_reached" and PREFIX in framer.pending
        if pending:
            event("incomplete_at_stop", buffered_bytes=len(framer.pending))

    segments = [boot.report() for boot in boots]
    sequence = {key: sum(segment[key] for segment in segments)
                for key in ("missing", "duplicate", "out_of_order", "gap_positions_observed")}
    restarts = max(0, len(segments) - 1)
    times = [row["elapsed_s"] for row in rows]
    longest = max((segment["longest_in_order_streak"] for segment in segments), default=0)
    report = dict(
        schema_version=1, source=source, port=args.port, target_frames=args.frames,
        timeout_s=args.timeout, sample_every=args.sample_every,
        ended_at=datetime.now(timezone.utc).isoformat(), reason=reason, elapsed_s=clock() - start,
        valid=len(rows), invalid=errors.total(), errors=dict(errors), incomplete_at_stop=bool(pending),
        **sequence, restarts=restarts, longest_in_order_streak=longest, bytes_read=usb_bytes,
        host_packet_validation_rate=len(rows) / (len(rows) + errors.total())
        if rows or errors.total() else None,
        serial_error=serial_error, first_valid_wait_s=times[0] if times else None,
        rx_fps=receive_rate(times), max_interframe_s=max(np.diff(times), default=None),
        timings_ms=timing_stats(rows), detections=detection_stats(rows), boot_segments=segments,
        memory_sampling_stage="before USB send; RGB888 freed; JPEG and Base64 buffers live",
    )
    (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{output / 'report.json'} valid={len(rows)}/{args.frames} invalid={errors.total()} "
          f"missing={sequence['missing']} restarts={restarts} reason={reason}", flush=True)
    if reason == "interrupted":
        return 130
    return int(reason != "target_reached" or errors.total() > 0 or restarts > 0
               or longest < args.frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--frames", type=int, default=1000)
    parser.add_argument("--timeout", type=float, default=900)
    parser.add_argument("--output", type=Path, default=Path("logs/captures/s03_benchmark"))
    parser.add_argument("--progress-every", type=float, default=10, metavar="SECONDS")
    parser.add_argument("--sample-every", type=int, default=0, metavar="FRAMES")
    args = parser.parse_args()
    if args.frames < 1 or args.sample_every < 0:
        parser.error("use positive --frames and nonnegative --sample-every")
    if any(not math.isfinite(value) or value <= 0 for value in (args.timeout, args.progress_every)):
        parser.error("timeout and progress interval must be finite and positive")
    os.umask(0o077)
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        return run(args, Path(mkdtemp(prefix="run-", dir=args.output)))
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
