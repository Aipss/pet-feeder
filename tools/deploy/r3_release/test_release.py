"""Offline tests of the extracted manual release. No serial or flasher backend."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import serial

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "dist/windows_flash"
NAME = "H05-B1-PWR-R3"
BUILD = ROOT / "firmware/petfeeder/build"
RELEASE = NAME + "-500MS-ONCE"


class FakePort:
    """Generate only synthetic replies, using the R3 host test's field layout."""
    def __init__(self, template, timeout=False):
        self.template = template
        self.timeout = timeout
        self.rx = queue.Queue()
        self.sent = []
        self.beats = 0

    def reply(self, event, **changes):
        fields = dict(self.template, ms=500, **changes)
        items = " ".join(f"{k}={v}" for k,v in fields.items())
        line = f"@R2 {NAME} {event} {items} #\n".encode()
        for pos in range(0,len(line),313):
            self.rx.put(line[pos:pos+313])

    def read(self,n):
        try:
            return self.rx.get(timeout=.005)
        except queue.Empty:
            return b""

    def write(self,data):
        cmd = data.decode().strip()
        self.sent.append(cmd)
        if cmd == "servo power status":
            self.reply("status")
        elif cmd == "servo power off" or cmd == "STOP":
            self.reply("off",off_applied=1)
        elif cmd == "servo power on 500":
            self.reply("challenge",state="armed")
        elif cmd == "servo power GO 77":
            self.reply("enabled",state="on",GPIO1=1,input_level=1,output_latch=1,requested_level=1)
        elif cmd.startswith("servo power beat 77 "):
            if self.timeout:
                raise serial.SerialTimeoutException("simulated")
            self.beats += 1
            if self.beats == 3:
                self.reply("end")
        else:
            raise AssertionError(cmd)
        return len(data)


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        with zipfile.ZipFile(DIST/(RELEASE+".zip")) as z:
            if z.testzip() or len(set(z.namelist())) != len(z.namelist()):
                raise ValueError("Corrupt release")
            z.extractall(cls.root)
        spec = importlib.util.spec_from_file_location("entry",cls.root/"b1.py")
        cls.b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.b)
        cls.b.verify()
        sys.path.insert(0,str(cls.root/"client"))
        import power
        cls.power = power
        cls.templates = {}
        for case in ("normal","delayed"):
            line = subprocess.check_output([BUILD/"host-r3/r3_0",case],text=True,timeout=3).splitlines()[-1]
            frame = power.parse(line,NAME)
            frame.pop("event")
            cls.templates[case] = frame

    @classmethod
    def tearDownClass(cls):
        sys.path.pop(0)
        cls.temp.cleanup()

    def setUp(self):
        self.marker = self.root/"B1-500.used"
        self.marker.unlink(missing_ok=True)  # isolated temporary test directory only
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch("serial.Serial",side_effect=AssertionError("No device")))
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def test_seal_and_firmware(self):
        build = BUILD/("deploy-"+NAME)
        elf = hashlib.sha256((build/"petfeeder.elf").read_bytes()).hexdigest()
        src = DIST/(NAME+".zip")
        self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(),self.b.SEALED)
        with zipfile.ZipFile(src) as z:
            m = json.loads(z.read("manifest.json"))
            self.assertTrue(m["sealed"])
            self.assertEqual(elf,m["elf_sha256"])
            self.assertEqual(elf,self.b.ELF)
            self.assertEqual(m["images"],json.loads((self.root/"manifest.json").read_bytes())["images"])
            for path in ("bootloader/bootloader.bin","partition_table/partition-table.bin","petfeeder.bin"):
                file = Path(path).name
                self.assertEqual(z.read(file),(build/path).read_bytes())
                self.assertEqual(z.read(file),(self.root/file).read_bytes())
            for file in ("power.py","r2_transport.py"):
                self.assertEqual(z.read(file),(self.root/"client"/file).read_bytes())
        for file in ("flash.ps1","b1.py"):
            self.assertEqual((self.root/file).read_bytes(),Path(__file__).with_name(file).read_bytes())

    def test_tamper(self):
        path = self.root/"petfeeder.bin"
        original = path.read_bytes()
        try:
            path.write_bytes(original[:-1])
            with self.assertRaises(ValueError):
                self.b.verify()
        finally:
            path.write_bytes(original)

    def test_flash_arguments(self):
        for version,verb in ((4,"write_flash"),(5,"write-flash")):
            args = self.b.flash_command(version)
            self.assertIn(verb,args)
            self.assertEqual(args[3:9],["--chip","esp32s3","--port","COM17","--baud","460800"])
            self.assertEqual(args[-6::2],["0x0","0x9000","0x10000"])
            self.assertFalse(any("erase" in s for s in args))
        with self.assertRaises(ValueError):
            self.b.flash_command(3)
        with patch("subprocess.run") as run, patch("sys.stdin.isatty",return_value=True),patch("builtins.input",return_value="no"):
            with self.assertRaises(SystemExit):
                self.b.flash()
            run.assert_not_called()

    def test_mode_port_and_second_claim(self):
        self.marker.touch()
        for args in (["once","--port","COM18"],["repeat","--port","COM17"],["flash","--port","COM17"],
                     ["once","--port","COM17"],["once","--port","COM17","1000"]):
            with patch.object(sys,"argv",["b1.py"]+args),patch.object(self.b,"flash") as fn, self.assertRaises(SystemExit):
                self.b.main()
            fn.assert_not_called()
        with patch("sys.stdin.isatty",return_value=True),patch("builtins.input",return_value="servo power on 500"):
            with self.assertRaises(FileExistsError):
                self.b.manual_input("once","test")("")

    def test_duration_and_terminal(self):
        with patch("sys.stdin.isatty",return_value=False), self.assertRaises(RuntimeError):
            self.b.manual_input("once","test")("")
        for text in ("servo power on 1000","servo power on 2000","servo power on 500\nSTOP","GO 77"):
            with patch("sys.stdin.isatty",return_value=True),patch("builtins.input",return_value=text):
                with self.assertRaises(RuntimeError):
                    self.b.manual_input("once","test")("")
        self.assertFalse(self.marker.exists())

    def test_fault_diagnostics(self):
        self.marker.touch()
        for action in ("status","off"):
            port = FakePort(self.templates["delayed"])
            summary = {}
            self.power.run(port,io.StringIO(),"manual",summary,self.b.manual_input(action,"test"))
            self.assertEqual(port.sent,["servo power "+action])
            self.assertTrue(summary["inhibit"])
            self.assertEqual(summary["diagnostics"][-1]["reason"],"gpio_readback_fault")
        port = FakePort(self.templates["delayed"])
        with patch("sys.stdin.isatty",return_value=True),patch("builtins.input",return_value="servo power on 500"):
            with self.assertRaises(RuntimeError):
                self.power.run(port,io.StringIO(),"manual",{},lambda _: "servo power on 500")
        self.assertEqual(port.sent,["servo power status"])

    def simulated(self,token,timeout=False):
        self.port = FakePort(self.templates["normal"],timeout)
        self.report = {}
        with patch("sys.stdin.isatty",return_value=True),patch("builtins.input",side_effect=["servo power on 500",token]):
            self.power.run(self.port,io.StringIO(),"manual",self.report,self.b.manual_input("once","test"))
        self.b.check_once(self.report)

    def test_once_and_missing_evidence(self):
        self.simulated("GO 77")
        self.assertTrue(self.marker.exists())
        self.assertEqual(self.port.sent.count("servo power GO 77"),1)
        self.assertEqual(self.port.sent[-2:],["STOP","servo power status"])
        for key,value in (("fault",1),("first_input",1),("pending",1),("missing",1),("samples",4),("rebound",1)):
            with patch.dict(self.report["diagnostics"][-1],{key:value}),self.assertRaises(RuntimeError):
                self.b.check_once(self.report)

    def test_bad_token(self):
        with self.assertRaises(RuntimeError):
            self.simulated("GO 78")
        self.assertTrue(self.marker.exists())
        self.assertEqual(self.port.sent,["servo power status","servo power on 500","STOP","servo power status"])

    def test_write_timeout(self):
        with self.assertRaises(serial.SerialTimeoutException):
            self.simulated("GO 77",True)
        self.assertEqual(self.report["write_timeouts"],1)
        self.assertEqual(self.port.sent.count("servo power GO 77"),1)
        self.assertEqual(self.port.sent[-2:],["STOP","servo power status"])
        self.assertTrue(self.marker.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
