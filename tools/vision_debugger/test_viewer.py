"""S02 regression checks using S01 captures and Linux pseudo-terminals."""

import base64
import errno
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import numpy as np
import serial

from protocol import Framer, MAX_LINE
from viewer import (COLORS, Frame, ROI, USB, annotate, now_iso, replay, save_frame,
                    status_lines)

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parents[1] / "logs/captures/s01_usb"


def packet(meta, raw, **changes):
    fields = dict(meta, jpeg=base64.b64encode(raw).decode("ascii"))
    fields.update(changes)
    return b"\n@PETFRAME@" + json.dumps(fields).encode() + b"\n"


def send(fd, data):
    while data:
        data = data[os.write(fd, data):]


class ViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples = list(replay(SAMPLES))

    def test_replay_roi_and_snapshot(self):
        self.assertEqual(len(self.samples), 3)
        for meta, jpeg, image in self.samples:
            self.assertEqual(image.shape, (240, 320, 3))
            self.assertEqual(meta["detections"], [])
            np.testing.assert_array_equal(annotate(Frame(meta, jpeg, image, 0, ""), None), image)

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            roi = ROI(folder / "roi.json", 2)
            roi.configure(320, 240)
            roi.mouse(cv2.EVENT_LBUTTONDOWN, 10, 20, 0, None)
            roi.mouse(cv2.EVENT_LBUTTONUP, 700, 500, 0, None)
            self.assertEqual(roi.box, [5, 10, 320, 240])
            roi.mouse(cv2.EVENT_LBUTTONDOWN, 2, 200, 0, None)
            roi.mouse(cv2.EVENT_LBUTTONUP, 2, 240, 0, None)
            self.assertEqual(roi.box, [5, 10, 320, 240])
            roi.save()
            loaded = ROI(roi.path, 1)
            loaded.configure(320, 240)
            self.assertEqual(loaded.data(), roi.data())
            self.assertEqual(loaded.data()["normalized_roi"], [5 / 320, 10 / 240, 1, 1])
            loaded.configure(640, 480)
            self.assertIsNone(loaded.box)
            loaded.clear()

            meta, jpeg, image = self.samples[-1]
            frame = Frame(meta, jpeg, image, 0, now_iso())
            saved = save_frame(folder, frame, roi, "USB", True)
            data = json.loads((saved / "frame.json").read_text())
            self.assertNotIn("jpeg", data)
            self.assertTrue(data["stale"])
            self.assertFalse(data["detections_reviewed"])
            self.assertEqual(data["received_at"], frame.timestamp)
            self.assertEqual(data["roi"], roi.box)
            self.assertEqual({key: data[key] for key in meta}, meta)
            self.assertEqual((saved / "frame.jpg").read_bytes(), jpeg)
            preview = cv2.imread(str(saved / "frame_annotated.png"))
            self.assertEqual(tuple(preview[10, 5]), (0, 220, 255))

    def test_boxes_and_status(self):
        meta, jpeg, image = self.samples[0]
        meta = dict(meta, detections=[
            {"class": "cat", "score": 0.931, "box": [-10, -4, 70, 80]},
            {"class": "dog", "score": 0.852, "box": [260, 180, 400, 300]},
            {"class": "cat", "score": 0.753, "box": [100, 50, 150, 100]},
            {"class": "cat", "score": 0.99, "box": [-60, 10, -50, 90]},
        ])
        frame = Frame(meta, jpeg, image, 0, now_iso())
        with patch("cv2.putText", wraps=cv2.putText) as draw:
            preview = annotate(frame, None)
        for x, y, label in ((0, 80, "cat"), (319, 239, "dog"), (100, 100, "cat")):
            self.assertEqual(tuple(preview[y, x]), COLORS[label])
        self.assertEqual([call.args[1] for call in draw.call_args_list],
                         ["CAT 0.931", "DOG 0.852", "CAT 0.753"])
        usb = USB(None)
        status = "\n".join(status_lines(frame, "USB", "USB open", True, None, 20, usb.counts))
        for field in ("STALE", "Pipeline --", "USB Rx --", "ESP inference FPS --",
                      "GUI submit 20.0", frame.timestamp, "RAM free/min/largest"):
            self.assertIn(field, status)

    def test_framer_bounds(self):
        framer = Framer()
        self.assertEqual(list(framer.feed(b"boot log\n@PET")), [])
        self.assertEqual(list(framer.feed(b"FRAME@" + b"x" * MAX_LINE)), [None])
        self.assertLessEqual(len(framer.pending), MAX_LINE)
        self.assertEqual(list(framer.feed(b"junk\n@PETFRAME@ok\n")), [b"ok"])

    def test_reconnect(self):
        meta, jpeg, _ = self.samples[0]
        with TemporaryDirectory() as tmp:
            link = Path(tmp) / "serial"
            usb = USB(SimpleNamespace(port=str(link), baud=115200, stale_after=2))
            with patch("viewer.time", SimpleNamespace(monotonic=lambda: 100)):
                self.assertEqual(list(usb.poll()), [])
                self.assertEqual(usb.retry_at, 101)
            master, slave = pty.openpty()
            try:
                link.symlink_to(os.ttyname(slave))
                with patch("viewer.time", SimpleNamespace(monotonic=lambda: 100.5)):
                    self.assertEqual(list(usb.poll()), [])
                    self.assertIsNone(usb.port)
                self.assertEqual(usb.counts["serial_errors"], 1)
                with patch("viewer.time", SimpleNamespace(monotonic=lambda: 101)):
                    self.assertEqual(list(usb.poll()), [])
                    self.assertIsNotNone(usb.port)
                    send(master, packet(meta, jpeg))
                    frames = []
                    for _ in range(10):
                        frames.extend(usb.poll())
                        if frames:
                            break
                self.assertEqual(len(frames), 1)
                self.assertEqual(frames[0].jpeg, jpeg)
            finally:
                usb.close()
                os.close(master)
                os.close(slave)

    def test_usb_faults_and_probe_cli(self):
        meta, jpeg, _ = self.samples[0]
        master, slave = pty.openpty()
        self.addCleanup(os.close, slave)
        device = os.ttyname(slave)
        usb = USB(SimpleNamespace(port=device, baud=115200, stale_after=0.1))
        self.addCleanup(usb.close)
        self.addCleanup(lambda: os.close(master) if master is not None else None)
        self.assertEqual(list(usb.poll()), [])
        with self.assertRaises(OSError):
            serial.Serial(device, 115200, timeout=0.03, exclusive=True)

        faults = (b"boot noise\n@PETFRAME@{truncated"
                  + packet(meta, jpeg, jpeg="!!!")
                  + packet(meta, jpeg, jpeg="/9j/2Q=="))
        good = packet(meta, jpeg)
        def write_stream():
            send(master, faults + good[:37])
            time.sleep(0.03)
            send(master, good[37:] + packet(meta, jpeg, frame=meta["frame"] + 2)
                 + packet(meta, jpeg, boot_id=123, frame=1))

        writer = threading.Thread(target=write_stream, daemon=True)
        writer.start()
        frames = []
        deadline = time.monotonic() + 3
        while len(frames) < 3 and time.monotonic() < deadline:
            frames.extend(usb.poll())
        writer.join(timeout=1)
        self.assertEqual(usb.counts, dict(valid=3, damaged=3, empty=3, missing=1,
                                         nonmonotonic=0, restarts=1, serial_errors=0))
        self.assertEqual([frame.meta["boot_id"] for frame in frames],
                         [meta["boot_id"], meta["boot_id"], 123])
        self.assertEqual(list(usb.poll()), [])
        usb.close()

        cmd = [sys.executable, "-B", str(HERE / "serial_probe.py"), "--port", device,
               "--frames", "2", "--timeout", "5"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as probe:
            try:
                deadline = time.monotonic() + 2
                while True:
                    try:
                        with serial.Serial(device, 115200, exclusive=True):
                            pass
                    except OSError as exc:
                        self.assertIn(exc.errno, (None, errno.EAGAIN))
                        break
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.02)
                send(master, faults + good + packet(meta, jpeg, frame=meta["frame"] + 1))
                out, err = probe.communicate(timeout=6)
            finally:
                if probe.poll() is None:
                    probe.kill()
            self.assertEqual(probe.returncode, 0, err)
        report = json.loads(out)
        for key, value in dict(valid=2, damaged=3, missing=0, restarts=0, empty=2).items():
            self.assertEqual(report[key], value, report)
        print("PTY serial_probe:", json.dumps(report), flush=True)

        list(usb.poll())
        os.close(master)
        master = None
        list(usb.poll())
        self.assertIsNone(usb.port)
        self.assertEqual(usb.counts["serial_errors"], 1)
        list(usb.poll())
        self.assertEqual(usb.counts["serial_errors"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
