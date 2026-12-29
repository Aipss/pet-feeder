"""Headless capture regressions with archived images and a Linux PTY."""

import json
import os
from pathlib import Path
import pty
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np
import serial

from test_viewer import HERE, SAMPLES, packet, replay, send
from viewer import COLORS, main


class HeadlessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name)
        self.env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}

    def test_replay_and_sheet_without_highgui(self):
        for synthetic in (False, True):
            with self.subTest(synthetic=synthetic):
                target = self.output / str(synthetic)
                argv = ["viewer.py", "--headless", "--replay", str(SAMPLES),
                        "--output", str(target), "--max-samples", "2", "--sample-every", "1"]
                if synthetic:
                    argv += ["--synthetic-boxes", "--save-positive", "--max-positive", "1"]
                with patch.dict(os.environ, self.env, clear=True), patch.object(sys, "argv", argv):
                    with patch.multiple(cv2, **{
                        name: lambda *a, **k: self.fail("HighGUI called")
                        for name in ("namedWindow", "imshow", "waitKey", "setMouseCallback")
                    }):
                        self.assertEqual(main(), 0)
                session = next(target.glob("session-*"))
                report = json.loads((session / "summary.json").read_text())
                self.assertEqual(report["samples_saved"], 1 if synthetic else 2)
                self.assertEqual(report["gui_submissions"], 0)
                self.assertEqual(report["vision_state"]["window_count"], 1)
                self.assertIsNotNone(cv2.imread(str(session / "contact_sheet.jpg")))
                folders = sorted(session.glob("*/frame.json"))
                for path, (meta, raw, image) in zip(folders, replay(SAMPLES)):
                    data = json.loads(path.read_text())
                    self.assertEqual((path.parent / "frame.jpg").read_bytes(), raw)
                    self.assertEqual(data["roi"], [0, 160, 320, 240])
                    self.assertFalse(data["detections_reviewed"])
                    self.assertNotIn("jpeg", data)
                    state = data["vision_state"]
                    self.assertEqual((state["state"], state["window_count"]), ("ABSENT", 1))
                    self.assertEqual(state["pet_in_roi_raw"], synthetic)
                    self.assertEqual(state["pet_in_roi_raw"], data["roi_evaluation"]["pet_in_roi_raw"])
                    for key in ("frame", "boot_id", "width", "height", "cat_ms", "dog_ms"):
                        self.assertEqual(data[key], meta[key])
                    preview = cv2.imread(str(path.parent / "frame_annotated.png"))
                    self.assertFalse(np.array_equal(preview[180, 100], image[180, 100]))
                    self.assertEqual(tuple(preview[239, 319]), (0, 220, 255))
                    if synthetic:
                        self.assertIn("SYNTHETIC", data["source"])
                        self.assertEqual(tuple(preview[90, 0]), COLORS["cat"])
                        self.assertEqual(tuple(preview[200, 240]), COLORS["dog"])
                    else:
                        self.assertEqual(data["detections"], [])

    def test_pty_target_timeout_and_interrupt(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        device = os.ttyname(slave)
        meta, raw, _ = next(replay(SAMPLES))
        for scenario in ("target", "timeout", "interrupt"):
            output = self.output / scenario
            cmd = [sys.executable, "-B", str(HERE / "viewer.py"), "--headless", "--port", device,
                   "--timeout", "0.7" if scenario == "timeout" else "4",
                   "--frames", "3", "--sample-every", "1", "--max-empty", "1",
                   "--save-positive", "--max-samples", "2", "--output", str(output)]
            if scenario == "timeout":
                config = self.output / "vision.json"
                config.write_text(json.dumps({"stale_timeout_ms": 100}))
                cmd += ["--vision-config", str(config)]
            with subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                try:
                    deadline = time.monotonic() + 2
                    while True:
                        try:
                            with serial.Serial(device, 115200, exclusive=True):
                                pass
                        except serial.SerialException:
                            break
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(0.01)
                    if scenario == "target":
                        send(master, b"\n@PETFRAME@{" + packet(meta, raw, frame=1))
                        send(master, packet(meta, raw, frame=2))
                        send(master, packet(meta, raw, frame=3, detections=[
                            {"class": "dog", "score": 0.9, "box": [1, 1, 5, 5]}]))
                    if scenario == "timeout":
                        send(master, packet(meta, raw, frame=1))
                    if scenario == "interrupt":
                        child.send_signal(signal.SIGINT)
                    out, err = child.communicate(timeout=6)
                finally:
                    if child.poll() is None:
                        child.kill()
            code, reason = {"target": (0, "target_reached"), "timeout": (1, "timeout"),
                            "interrupt": (130, "interrupted")}[scenario]
            self.assertEqual(child.returncode, code, (out, err))
            session = next(output.glob("session-*"))
            report = json.loads((session / "summary.json").read_text())
            self.assertEqual(report["source"], "PTY")
            self.assertEqual(report["reason"], reason)
            if scenario == "target":
                self.assertEqual((report["valid"], report["damaged"]), (3, 1))
                self.assertEqual((report["empty_saved"], report["positive_saved"]), (1, 1))
                self.assertGreater(report["usb_rx_fps"], 0)
                state = report["vision_state"]
                self.assertEqual((state["state"], state["window_count"], state["frame_id"]),
                                 ("ABSENT", 3, 3))
                for path in session.glob("*/frame.json"):
                    data = json.loads(path.read_text())
                    self.assertEqual(data["source"], "PTY")
                    self.assertTrue(data["received_at"])
                    self.assertEqual((path.parent / "frame.jpg").read_bytes(), raw)
            if scenario == "timeout":
                self.assertEqual(report["valid"], 1)
                state = report["vision_state"]
                self.assertEqual((state["state"], state["reason"]), ("UNKNOWN", "stale"))
                self.assertFalse(state["pet_present"])
            with serial.Serial(device, 115200, exclusive=True):
                pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
