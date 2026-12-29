"""Display PetFeeder USB frames or replay local JPEG/JSON pairs."""

import argparse
from collections import Counter, deque
from dataclasses import asdict, dataclass
from datetime import datetime
import json
import math
import os
from pathlib import Path
import sys
from tempfile import mkdtemp
import time
from uuid import uuid4

import cv2
import numpy as np
import serial

from protocol import Framer, decode_frame, decode_jpeg, validate_metadata
from roi import DEFAULT_THRESHOLDS, evaluate_frame, validate_config
from vision_state import VisionConfig, VisionStateTracker

WINDOW = "PetFeeder Vision Debugger"
COLORS = {"cat": (0, 220, 0), "dog": (255, 160, 0)}
FONT = cv2.FONT_HERSHEY_SIMPLEX
INVALID = (ValueError, OverflowError, RecursionError, cv2.error)
RUNTIME_ERRORS = (OSError,) + INVALID


@dataclass
class Frame:
    meta: dict
    jpeg: bytes
    image: np.ndarray
    received: float
    timestamp: str


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def rate(times):
    if len(times) > 1 and times[-1] > times[0]:
        return (len(times) - 1) / (times[-1] - times[0])
    return None


def display_number(value, digits=1):
    return "--" if value is None else f"{value:.{digits}f}"


class USB:
    def __init__(self, args):
        self.args = args
        self.port = None
        self.framer = Framer()
        self.retry_at = 0
        self.status = "Waiting for USB"
        self.counts = Counter(dict.fromkeys(
            ("valid", "damaged", "missing", "nonmonotonic", "restarts", "empty", "serial_errors"), 0))
        self.times = deque(maxlen=30)
        self.previous = None

    def poll(self):
        if time.monotonic() < self.retry_at:
            return
        try:
            if self.port is None:
                self.port = serial.Serial(self.args.port, self.args.baud, timeout=0.03,
                                          exclusive=True)
                self.framer = Framer()
                self.times.clear()
                self.status = "USB open"
            data = self.port.read(min(self.port.in_waiting or 1, 8192))
        except OSError as exc:
            self.close()
            self.counts["serial_errors"] += 1
            self.status = f"USB error: {exc}"
            print(self.status, file=sys.stderr)
            self.retry_at = time.monotonic() + 1
            return
        for payload in self.framer.feed(data):
            try:
                if payload is None:
                    raise ValueError("oversized packet")
                meta, jpeg, image = decode_frame(payload)
            except INVALID:
                self.counts["damaged"] += 1
                continue
            received = time.monotonic()
            if self.previous:
                boot, number = self.previous
                if boot != meta["boot_id"]:
                    self.counts["restarts"] += 1
                    self.times.clear()
                else:
                    step = (meta["frame"] - number) & 0xFFFFFFFF
                    if 0 < step < 0x80000000:
                        self.counts["missing"] += step - 1
                    else:
                        self.counts["nonmonotonic"] += 1
            if self.times and received - self.times[-1] >= self.args.stale_after:
                self.times.clear()
            self.times.append(received)
            self.previous = meta["boot_id"], meta["frame"]
            self.counts["valid"] += 1
            self.counts["empty"] += not meta["detections"]
            yield Frame(meta, jpeg, image, received, now_iso())

    def close(self):
        if self.port is not None:
            port, self.port = self.port, None
            port.close()


def replay(directory):
    paths = sorted([*directory.glob("*.json"), *directory.glob("*/frame.json")])
    pairs = [path for path in paths if path.with_suffix(".jpg").is_file()]
    if not pairs:
        raise ValueError(f"No JPEG/JSON pairs in {directory}")
    for path in pairs:
        meta = validate_metadata(json.loads(path.read_text(encoding="utf-8")))
        jpeg = path.with_suffix(".jpg").read_bytes()
        yield meta, jpeg, decode_jpeg(meta, jpeg)


class ROI:
    """Half-open rectangle in original image coordinates."""

    def __init__(self, path, scale):
        self.path = path
        self.scale = scale
        self.size = None
        self.thresholds = DEFAULT_THRESHOLDS.copy()
        self.box = self.start = self.end = None

    def configure(self, width, height):
        if self.size == (width, height):
            return
        self.size = width, height
        self.thresholds = DEFAULT_THRESHOLDS.copy()
        self.clear()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.thresholds = validate_config(data, width, height)
            self.box = data["roi"]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
            print(f"ROI load: {exc}", file=sys.stderr)

    def clear(self):
        self.box = self.start = self.end = None

    def point(self, x, y):
        width, height = self.size
        return (max(0, min(width - 1, x // self.scale)),
                max(0, min(height - 1, y // self.scale)))

    def candidate(self):
        x1, y1 = self.start
        x2, y2 = self.end
        if x1 != x2 and y1 != y2:
            return [min(x1, x2), min(y1, y2), max(x1, x2) + 1, max(y1, y2) + 1]
        return None

    def mouse(self, event, x, y, flags, param):
        if self.size is None:
            return
        if event == cv2.EVENT_LBUTTONDOWN:
            width, height = self.size
            if 0 <= x < width * self.scale and 0 <= y < height * self.scale:
                self.start = self.end = self.point(x, y)
        elif self.start is not None and event in (cv2.EVENT_MOUSEMOVE, cv2.EVENT_LBUTTONUP):
            self.end = self.point(x, y)
            if event == cv2.EVENT_LBUTTONUP:
                self.box = self.candidate() or self.box
                self.start = self.end = None

    def data(self):
        width, height = self.size
        return {"width": width, "height": height, "roi": self.box,
                "normalized_roi": [value / bound for value, bound
                                   in zip(self.box, (width, height, width, height))]
                if self.box else None, **self.thresholds}

    def save(self):
        if self.box is None:
            print("No ROI selected")
            return
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            tmp.write_text(json.dumps(self.data(), indent=2) + "\n", encoding="utf-8")
            tmp.replace(self.path)
        finally:
            tmp.unlink(missing_ok=True)
        print(f"ROI saved to {self.path}")


def annotate(frame, roi, drag=None, *, shade_roi=False, evaluation=None):
    output = frame.image.copy()
    height, width = output.shape[:2]
    if roi and shade_roi:
        x1, y1, x2, y2 = roi
        region = output[y1:y2, x1:x2]
        tint = np.full_like(region, (0, 220, 255))
        cv2.addWeighted(region, 0.8, tint, 0.2, 0, dst=region)
    for index, det in enumerate(frame.meta["detections"]):
        x1, y1, x2, y2 = det["box"]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(width - 1, x2), min(height - 1, y2)
        if x1 > x2 or y1 > y2:
            continue
        label = det["class"]
        color = COLORS[label]
        cv2.rectangle(output, (x1, y1), (x2, y2), color, 1)
        caption = f"{label.upper()} {det['score']:.3f}"
        if evaluation and evaluation["detections"]:
            overlap = evaluation["detections"][index]["bbox_roi_overlap"]
            if overlap is not None:
                caption += f" ROI {overlap:.0%}"
        (length, text_height), baseline = cv2.getTextSize(caption, FONT, 0.4, 1)
        left = min(x1, max(0, width - length - 1))
        top = y1 - 3 if y1 >= text_height + 3 else min(height - baseline - 1, y1 + text_height + 2)
        cv2.rectangle(output, (left, top - text_height), (left + length, top + baseline),
                      (0, 0, 0), cv2.FILLED)
        cv2.putText(output, caption, (left, top), FONT, 0.4, color, 1, cv2.LINE_AA)
    for box, color in ((roi, (0, 220, 255)), (drag, (255, 255, 0))):
        if box:
            x1, y1, x2, y2 = box
            cv2.rectangle(output, (x1, y1), (x2 - 1, y2 - 1), color, 1)
    return output


def evaluate_roi(frame, config):
    meta = frame.meta
    return evaluate_frame(meta["detections"], meta["width"], meta["height"], config)


def save_frame(output, frame, roi, source, stale, *, headless=False, vision_state=None):
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    meta = frame.meta.copy()
    meta.pop("jpeg", None)
    if source.startswith("OFFLINE") and meta.get("received_at"):
        meta["original_received_at"] = meta["received_at"]
    config = roi.data()
    evaluation = evaluate_roi(frame, config)
    meta.update(source=source, stale=stale, saved_at=now_iso(),
                received_at=frame.timestamp if source in ("USB", "PTY") else None,
                roi=config["roi"], normalized_roi=config["normalized_roi"],
                roi_evaluation=evaluation,
                detections_reviewed=False)
    meta.pop("vision_state", None)
    if vision_state is not None:
        meta["vision_state"] = asdict(vision_state)
    stem = f"{time.time_ns()}_{meta['boot_id']:08x}_{meta['frame']:010d}_{uuid4().hex}"
    folder = output / stem
    staging = output / f".{stem}"
    staging.mkdir(mode=0o700)
    try:
        (staging / "frame.jpg").write_bytes(frame.jpeg)
        preview = annotate(frame, roi.box, shade_roi=headless, evaluation=evaluation)
        if headless:
            labels = [source, f"Frame {meta['frame']} | Boot {meta['boot_id']:08x}"]
            state = ("yes" if evaluation["pet_in_roi_raw"] else "no") if evaluation["valid"] else "invalid"
            labels.append(f"Pet in ROI: {state}")
            if vision_state is not None:
                labels.append(f"Vision state: {vision_state.state}")
            if stale:
                labels.append("STALE")
            preview = status_panel(preview, labels, min_width=320)
        elif source != "USB" or stale:
            labels = [source, "STALE"] if stale else [source]
            preview = status_panel(preview, labels)
        if not cv2.imwrite(str(staging / "frame_annotated.png"), preview):
            raise OSError("Could not encode preview")
        (staging / "frame.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        staging.rename(folder)
    finally:
        if staging.exists():
            for path in staging.iterdir():
                path.unlink()
            staging.rmdir()
    print(f"Saved {folder}")
    return folder


def status_panel(image, lines, min_width=640):
    height, width = image.shape[:2]
    canvas = np.full((height + 19 * len(lines) + 8, max(width, min_width), 3), 24, dtype=np.uint8)
    canvas[:height, :width] = image
    for index, line in enumerate(lines):
        cv2.putText(canvas, line[:98], (8, height + 19 * (index + 1)), FONT,
                    0.45, (235, 235, 235), 1, cv2.LINE_AA)
    return canvas


def status_lines(frame, source, connection, stale, rx_fps, refresh_fps, counts):
    state = "STALE | " if stale else ""
    lines = [f"{state}{source} | {connection}"]
    if frame:
        meta = frame.meta
        detections = Counter(det["class"] for det in meta["detections"])
        lines.extend([
            f"Frame {meta['frame']} | Boot {meta['boot_id']:08x} | Cat {detections['cat']} | Dog {detections['dog']}",
            f"CatDetect {meta['cat_ms']:.1f} ms | DogDetect {meta['dog_ms']:.1f} ms | "
            "Pipeline --",
        ])
    lines.append(f"USB Rx {display_number(rx_fps)} FPS | ESP inference FPS -- | GUI submit "
                 f"{display_number(refresh_fps)} FPS")
    if source == "USB":
        lines.extend([
            f"USB valid {counts['valid']} | bad {counts['damaged']} | gap {counts['missing']} | "
            f"order {counts['nonmonotonic']} | boots {counts['restarts']} | errors {counts['serial_errors']}",
            f"Last valid RX {frame.timestamp if frame else '--'}",
        ])
    if frame:
        lines.append(f"RAM free/min/largest {meta['internal_free']}/{meta['internal_min']}/"
                     f"{meta['internal_largest']} B | PSRAM {meta['psram_free']} B")
    lines.append("Drag ROI | R save ROI | C clear ROI | S save frame | Q quit")
    return lines


class CaptureSession:
    def __init__(self, args):
        self.args = args
        args.output.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.directory = Path(mkdtemp(prefix="session-", dir=args.output))
        self.saved = Counter()
        self.previews = []
        self.last_saved = None
        self.vision = VisionStateTracker(args.vision_config)
        self.vision_state = self.vision.get_state(0)

    def observe(self, frame, roi):
        roi.configure(frame.meta["width"], frame.meta["height"])
        if self.args.replay:
            # Snapshot directories do not establish a continuous capture sequence.
            self.vision.reset()
        evaluation = evaluate_roi(frame, roi.data())
        self.vision_state = self.vision.update(
            dict(evaluation, boot_id=frame.meta["boot_id"], frame=frame.meta["frame"]),
            0 if self.args.replay else frame.received * 1000,
        )

    def tick(self):
        if not self.args.replay:
            self.vision_state = self.vision.tick(time.monotonic() * 1000)

    def sample(self, frame, roi, source, index, *, final=False, stale=False):
        positive = bool(frame.meta["detections"])
        kind = "positive" if positive else "empty"
        limit = self.args.max_positive if positive else self.args.max_empty
        if (index == self.last_saved or self.saved.total() >= self.args.max_samples
                or (limit is not None and self.saved[kind] >= limit)):
            return False
        due = self.args.sample_every and index % self.args.sample_every == 0
        if not (final or due or (positive and self.args.save_positive)):
            return False
        folder = save_frame(self.directory, frame, roi, source, stale, headless=True,
                            vision_state=self.vision_state)
        self.saved[kind] += 1
        self.last_saved = index
        if len(self.previews) < 12:
            self.previews.append(folder / "frame_annotated.png")
        return True

    def finish(self, summary):
        summary["vision_state"] = asdict(self.vision_state)
        sheet = None
        if self.previews:
            cols = min(3, len(self.previews))
            rows = (len(self.previews) + cols - 1) // cols
            sheet = np.full((rows * 320, cols * 320, 3), 24, dtype=np.uint8)
            for index, path in enumerate(self.previews):
                image = cv2.imread(str(path))
                if image is None:
                    raise OSError(f"Could not read preview {path}")
                y, x = index // cols * 320, index % cols * 320
                height, width = image.shape[:2]
                if height > 320 or width > 320:
                    scale = 320 / max(height, width)
                    image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                    height, width = image.shape[:2]
                sheet[y:y + height, x:x + width] = image
            if not cv2.imwrite(str(self.directory / "contact_sheet.jpg"), sheet):
                raise OSError("Could not encode contact sheet")
        summary.update(empty_saved=self.saved["empty"], positive_saved=self.saved["positive"],
                       samples_saved=self.saved.total(), session=str(self.directory),
                       contact_sheet="contact_sheet.jpg" if sheet is not None else None)
        (self.directory / "summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def run(args):
    usb = None if args.replay else USB(args)
    frames = iter(replay(args.replay)) if args.replay else None
    source = "USB" if usb else ("OFFLINE REPLAY + SYNTHETIC BOXES" if args.synthetic_boxes
                               else "OFFLINE REPLAY")
    if usb and Path(args.port).resolve().is_relative_to("/dev/pts"):
        source = "PTY"
    session = CaptureSession(args) if args.headless else None
    first_rx = None
    reason = "finished"
    connection = "Offline"
    roi = ROI(args.roi, args.scale)
    started = time.monotonic()
    updates = deque(maxlen=30)
    next_replay = started
    frame = None
    shown = valid = 0
    window = False
    stale = False
    saved = False
    try:
        if not args.headless:
            if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
                raise ValueError("No desktop display. Use --headless or a desktop terminal.")
            cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
            window = True
            cv2.setMouseCallback(WINDOW, roi.mouse)
        while True:
            now = time.monotonic()
            if args.timeout and now - started >= args.timeout:
                reason = "timeout"
                break
            if usb:
                incoming = usb.poll()
                for frame in incoming:
                    valid += 1
                    if first_rx is None:
                        first_rx = frame.received
                    if session:
                        session.observe(frame, roi)
                        session.sample(frame, roi, source, valid)
                    if args.frames and valid >= args.frames:
                        break
                connection = usb.status
            elif frames is not None and now >= next_replay:
                pair = next(frames, None)
                if pair is None:
                    frames = None
                    connection = "Replay finished"
                else:
                    meta, jpeg, image = pair
                    if args.synthetic_boxes:
                        meta["synthetic_boxes"] = True
                        meta["detections"] = [
                            {"class": "cat", "score": 0.92, "box": [0, 0, 80, 90]},
                            {"class": "dog", "score": 0.87, "box": [240, 130, 319, 239]},
                        ]
                    source = ("OFFLINE REPLAY + SYNTHETIC BOXES" if meta.get("synthetic_boxes")
                              else "OFFLINE REPLAY")
                    connection = "Playing"
                    frame = Frame(meta, jpeg, image, now, now_iso())
                    valid += 1
                    if session:
                        session.observe(frame, roi)
                        session.sample(frame, roi, source, valid)
                    next_replay = now if session else now + 0.5
            if session:
                session.tick()
            stale = bool(usb and frame and
                         (usb.port is None or time.monotonic() - frame.received >= args.stale_after))
            rx_fps = rate(usb.times) if usb and not stale else None
            if frame:
                roi.configure(frame.meta["width"], frame.meta["height"])
            if window:
                image = (annotate(frame, roi.box, roi.candidate() if roi.start else None)
                         if frame else np.zeros((240, 320, 3), dtype=np.uint8))
                display = cv2.resize(image, None, fx=args.scale, fy=args.scale,
                                     interpolation=cv2.INTER_LINEAR)
                lines = status_lines(frame, source, connection, stale, rx_fps, rate(updates),
                                     usb.counts if usb else {})
                cv2.imshow(WINDOW, status_panel(display, lines))
                updates.append(time.monotonic())
                shown += 1
                key = cv2.waitKey(20) & 0xFF
                if key in (ord("q"), 27) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
                try:
                    if key == ord("c"):
                        roi.clear()
                    elif key == ord("r"):
                        roi.save()
                    elif key == ord("s") and frame:
                        save_frame(args.output, frame, roi, source, stale)
                except (OSError, cv2.error) as exc:
                    print(f"Save failed: {exc}", file=sys.stderr)
            if args.frames and valid >= args.frames:
                reason = "target_reached"
                break
            if args.headless:
                if not usb and frames is None:
                    reason = "replay_finished"
                    break
                time.sleep(0.01)
        if session:
            session.tick()
        if args.save_last and frame:
            if session:
                saved = session.sample(frame, roi, source, valid, final=True, stale=stale)
            else:
                save_frame(args.output, frame, roi, source, stale)
                saved = True
    except KeyboardInterrupt:
        reason = "interrupted"
    finally:
        try:
            if usb:
                usb.close()
        finally:
            if window:
                cv2.destroyAllWindows()
    summary = {
        "source": "OFFLINE REPLAY" if args.replay else source,
        "synthetic_requested": args.synthetic_boxes, "reason": reason, "target_frames": args.frames,
        "valid": valid, "usb": dict(usb.counts) if usb else None,
        "damaged": usb.counts["damaged"] if usb else 0,
        "usb_rx_fps": (valid - 1) / (frame.received - first_rx)
        if usb and first_rx is not None and frame.received > first_rx else None,
        "last_valid_rx": frame.timestamp if usb and frame else None,
        "last_frame": frame.meta["frame"] if frame else None,
        "boot_id": frame.meta["boot_id"] if frame else None,
        "gui_submissions": shown, "connection": connection, "stale": stale,
        "save_last": saved,
    }
    if session:
        session.finish(summary)
    print(json.dumps(summary))
    if reason == "interrupted":
        return 130
    return int((args.frames and valid < args.frames) or valid == 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--output", type=Path, default=Path("captures"))
    parser.add_argument("--roi", type=Path)
    parser.add_argument("--scale", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--frames", type=int)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--stale-after", type=float, default=2)
    parser.add_argument("--vision-config", dest="vision_config_path", type=Path,
                        help="Headless vision-state configuration JSON")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--synthetic-boxes", action="store_true")
    parser.add_argument("--save-last", action="store_true")
    parser.add_argument("--sample-every", type=int, default=0, metavar="FRAMES")
    parser.add_argument("--save-positive", action="store_true")
    parser.add_argument("--max-samples", type=int, default=10)
    parser.add_argument("--max-empty", type=int)
    parser.add_argument("--max-positive", type=int)
    args = parser.parse_args()
    if any(value is not None and value < 0 for value in
           (args.sample_every, args.max_samples, args.max_empty, args.max_positive)):
        parser.error("sample interval and limits must be nonnegative")
    if not args.headless and (args.sample_every or args.save_positive
                              or args.max_empty is not None or args.max_positive is not None):
        parser.error("automatic sampling requires --headless")
    if args.roi is None:
        args.roi = (Path(__file__).with_name("roi_example.json") if args.headless
                    else Path("captures/roi.json"))
    if args.synthetic_boxes and not args.replay:
        parser.error("--synthetic-boxes requires --replay")
    if args.frames is not None and args.frames < 1:
        parser.error("--frames must be positive")
    for value in (args.timeout, args.stale_after):
        if value is not None and (not math.isfinite(value) or value <= 0):
            parser.error("time limits must be finite and positive")
    if args.headless and not args.replay and args.timeout is None:
        args.timeout = 30
    if args.headless:
        os.umask(0o077)
    try:
        args.vision_config = VisionConfig()
        if args.vision_config_path is not None:
            if not args.headless:
                parser.error("--vision-config requires --headless")
            try:
                config = json.loads(args.vision_config_path.read_text(encoding="utf-8"))
                args.vision_config = VisionConfig(**config)
            except TypeError as exc:
                raise ValueError(f"Invalid vision configuration: {exc}") from exc
        return run(args)
    except RUNTIME_ERRORS as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
