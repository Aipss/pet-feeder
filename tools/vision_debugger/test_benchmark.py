"""Bounded benchmark CLI tests with archived JPEGs over Linux PTYs."""

import json
import os
from pathlib import Path
import pty
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

import cv2
import serial

from test_viewer import HERE, SAMPLES, packet, replay, send


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples = list(replay(SAMPLES))

    def setUp(self):
        self.master, slave = pty.openpty()
        self.device = os.ttyname(slave)
        self.addCleanup(os.close, slave)
        self.addCleanup(os.close, self.master)
        evidence = os.environ.get("PETFEEDER_S03_TEST_EVIDENCE")
        if evidence:
            self.output = Path(evidence) / self._testMethodName
        else:
            folder = TemporaryDirectory()
            self.addCleanup(folder.cleanup)
            self.output = Path(folder.name)

    def launch(self, scenario, frames, timeout=8, interval=0):
        output = self.output / scenario
        cmd = [sys.executable, "-B", str(HERE / "benchmark.py"), "--port", self.device,
               "--frames", str(frames), "--timeout", str(timeout), "--output", str(output),
               "--sample-every", str(interval), "--progress-every", "0.25"]
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.stderr.close)
        self.addCleanup(process.wait, 2)
        self.addCleanup(lambda: process.kill() if process.poll() is None else None)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                with serial.Serial(self.device, 115200, exclusive=True):
                    pass
            except serial.SerialException:
                return process, output
            self.assertIsNone(process.poll())
            time.sleep(0.01)
        self.fail("benchmark did not lock the PTY")

    def finish(self, process, output, code):
        stdout, stderr = process.communicate(timeout=10)
        self.assertEqual(process.returncode, code, (stdout, stderr))
        report_path = Path(stdout.split()[0])
        self.assertEqual(report_path.parent.parent, output)
        report = json.loads(report_path.read_text())
        self.assertEqual(report["source"], "pty")
        with serial.Serial(self.device, 115200, exclusive=True):
            pass
        print(stdout.strip(), flush=True)
        return report, report_path.parent, stderr

    def test_1000_archived_frames(self):
        process, output = self.launch("normal", 1000, interval=250)
        for i in range(1000):
            meta, jpeg, _ = self.samples[i % 3]
            send(self.master, packet(meta, jpeg, frame=i + 1))
        report, folder, stderr = self.finish(process, output, 0)
        self.assertEqual(report["valid"], 1000)
        self.assertEqual(report["longest_in_order_streak"], 1000)
        self.assertEqual(report["invalid"], 0)
        self.assertEqual(report["restarts"], 0)
        self.assertEqual(report["missing"], 0)
        self.assertEqual(report["host_packet_validation_rate"], 1)
        self.assertEqual(report["detections"]["empty"], 1000)
        for key in ("cat_ms", "dog_ms"):
            stats = report["timings_ms"][key]
            self.assertEqual(stats["count"], 1000)
            self.assertLessEqual(stats["p50"], stats["p95"])
            self.assertLessEqual(stats["p95"], stats["p99"])
        self.assertIsNone(report["timings_ms"]["capture_ms"])
        memory = report["boot_segments"][0]["memory_bytes"]["internal_free"]
        self.assertEqual(memory["delta_bytes"], 0)
        self.assertIsNotNone(memory["slope_bytes_per_frame"])
        self.assertIn("valid=", stderr)
        self.assertEqual(len((folder / "frames.jsonl").read_text().splitlines()), 1000)
        samples = sorted(folder.glob("sample_*.jpg"))
        self.assertEqual(len(samples), 4)
        self.assertEqual(samples[-1].read_bytes(), self.samples[0][1])
        self.assertEqual(samples[-1].stat().st_mode & 0o777, 0o600)

    def test_faults_and_reopen(self):
        meta, jpeg, image = self.samples[0]
        smaller = cv2.imencode(".jpg", cv2.resize(image, (160, 120)))[1].tobytes()
        process, output = self.launch("faults", 6)
        from protocol import MAX_LINE

        faults = (b"unrelated\n@PETFRAME@{broken}\n@PETFRAME@{\"jpeg\":\"unfinished"
                  + packet(meta, jpeg, jpeg="!!!")
                  + packet(meta, jpeg, jpeg="/9j/2Q==")
                  + packet(meta, smaller)
                  + b"@PETFRAME@" + b"x" * MAX_LINE + b"\n")
        send(self.master, faults)
        detections = [
            {"class": "cat", "score": 0.9, "box": [0, 0, 10, 10]},
            {"class": "dog", "score": 0.8, "box": [10, 10, 20, 20]},
        ]
        for frame in (0xFFFFFFFF, 0, 3, 0, 1):
            send(self.master, packet(meta, jpeg, frame=frame, detections=detections))
        send(self.master, packet(meta, jpeg, boot_id=1, frame=2))
        report, _, _ = self.finish(process, output, 1)
        self.assertEqual(report["errors"], dict(invalid_json=1, invalid_base64=1,
                             jpeg_decode_failed=1, size_mismatch=1, truncated=1,
                             oversized=1, invalid_metadata=0))
        self.assertEqual(report["restarts"], 1)
        self.assertEqual(report["duplicate"], 1)
        self.assertEqual(report["out_of_order"], 1)
        self.assertEqual(report["missing"], 1)
        self.assertEqual(report["gap_positions_observed"], 2)
        self.assertEqual(report["detections"]["both_positive"], 5)
        self.assertEqual(report["detections"]["confidence"]["cat"]["min"], 0.9)

        time.sleep(2)
        process, output = self.launch("reopen", 2)
        send(self.master, b"@PETFRAME@{\"jpeg\":\"unfinished")
        send(self.master, packet(meta, jpeg, boot_id=1, frame=8))
        send(self.master, packet(meta, jpeg, boot_id=1, frame=9))
        report, _, _ = self.finish(process, output, 1)
        self.assertEqual(report["valid"], 2)
        self.assertEqual(report["errors"]["truncated"], 1)
        self.assertEqual(report["boot_segments"][0]["boot_id"], 1)

    def test_timeout_and_interrupt(self):
        process, output = self.launch("timeout", 1, timeout=0.6)
        send(self.master, b"\n@PETFRAME@{\"jpeg\":\"partial")
        report, _, stderr = self.finish(process, output, 1)
        self.assertEqual(report["reason"], "timeout")
        self.assertTrue(report["incomplete_at_stop"])
        self.assertEqual(report["invalid"], 0)
        self.assertIsNone(report["first_valid_wait_s"])
        self.assertIn("valid=0/1", stderr)

        process, output = self.launch("interrupt", 1)
        process.send_signal(signal.SIGINT)
        report, _, _ = self.finish(process, output, 130)
        self.assertEqual(report["reason"], "interrupted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
