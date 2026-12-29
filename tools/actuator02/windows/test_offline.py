"""No serial or esptool imports. Uses only a supplied synthetic witness."""
from pathlib import Path
import io
import time
import tempfile
import unittest
from unittest.mock import patch
import deploy as tool
from diagnostic import Frames,Session,replay,parse,export,summary

ROOT=Path(__file__).resolve().parent


class Offline(unittest.TestCase):
    def setUp(self):
        self.log=(ROOT/"example-sim.log").read_bytes()
        self.lines=[x for x in self.log.splitlines() if x]
        self.last=next(x for x in self.lines if b" diagnostic " in x)

    def test_package(self):
        self.assertEqual(tool.verify()["scope"],"BATTERY_B_REMOVED_AND_SERVO_REMOVED")
        self.assertEqual(tool.measurements(ROOT/"isolation.csv")["BATTERY_B_STATIC_ISOLATION"],"PASS")

    def test_fragments(self):
        for n in (1,17,512,8192):
            s=Frames()
            for i in range(0,len(self.log),n):
                list(s.feed(self.log[i:i+n]))
            s.finish()
            d=s.final
            self.assertEqual(d["class"],"TRANSIENT_READBACK_HIGH")
            self.assertTrue(d["complete_exchange"])
            self.assertFalse(d["release"])
            self.assertEqual(d["short"][0]["read_cycles"],14)
            self.assertEqual(d["first_low_observed"],"t1")
            self.assertEqual(d["retries"],2)
            self.assertIn("CCOUNT_start",summary(d))

    def test_corrupt(self):
        for old,new in [(b"ACT02",b"ACT01"),(b"first_input=1",b"first_input=0"),
                        (b"mhz=240",b"mhz=80"),(b"cpu=0",b"cpu=1"),(b"pairs=1",b"pairs=3"),
                        (b"rewrite_before=1",b"rewrite_before=0"),(b"fault=1",b"fault=0"),
                        (b"state=fault",b"state=off"),(b"p0=",b"p5="),(b" #",b" cpu=0 #")]:
            self.assertIn(old,self.last)
            self.assertRaises(ValueError,parse,self.last.replace(old,new))

    def test_latch_and_truncation(self):
        for raw in [self.log+self.lines[0]+b"\n",self.log[:-2],b"X"*3200,self.log[:200]]:
            f=Frames()
            with self.assertRaises(ValueError):
                list(f.feed(raw))
                f.finish()

    def test_missing_event(self):
        f=Frames()
        list(f.feed(self.last+b"\n"))
        self.assertFalse(f.final["complete_exchange"])

    def test_csv(self):
        d=replay(ROOT/"example-sim.log")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"witness"
            export(d,p)
            for x in (".csv",".txt",".json"):
                self.assertGreater(p.with_suffix(x).stat().st_size,30)
            self.assertRaises(FileExistsError,export,d,p)

    def test_app_only(self):
        for major in (4,5):
            cmds=[cmd for cmd,h in tool.plan(major,ROOT)]
            self.assertEqual([c[-3] for c in cmds[:2]],["0x9000","0x10000"])
            self.assertEqual(cmds[2][-2],"0x10000")
            self.assertEqual(Path(cmds[2][-1]).name,"gpio-diag.bin")
            self.assertFalse(any("erase" in y.lower() for cmd in cmds for y in cmd))
        self.assertRaises(ValueError,tool.plan,3,ROOT)

    def test_abort_bad_readback(self):
        calls=[]
        def fake(cmd,**kw):
            calls.append(cmd)
            Path(cmd[-1]).write_bytes(b"bad")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertRaises(ValueError,tool.deploy,4,Path(tmp),"mock",lambda _:None,fake)
            self.assertEqual(len(calls),1)

    def test_console(self):
        class Port:
            data=b"telemetry\n"
            @property
            def in_waiting(self): return len(self.data)
            def read(self,n):
                data,self.data=self.data,b""
                return data
        class Keys:
            chars=iter("ISOLATED 3\b4294967295\r")
            def kbhit(self): return True
            def getwch(self): return next(self.chars)
        p=Port()
        s=Session(p,io.BytesIO(),io.StringIO())
        s.expires=time.monotonic()+2
        with patch("builtins.print"):
            self.assertEqual(s.console("",Keys()),"ISOLATED 4294967295")
            self.assertEqual(s.raw,b"telemetry\n")
            p.data=self.lines[0]+b"\n"
            self.assertRaises(ValueError,s.console,"",Keys())
            s.expires=0
            self.assertRaises(TimeoutError,s.console,"",Keys())

    def test_missing_stop_ack(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"cut.log"
            f.write_bytes(b"\n".join(self.lines[:-1])+b"\n")
            d=replay(f)
            self.assertFalse(d["complete_exchange"])
            self.assertFalse(d["digital_only"])

    def test_serial_identity(self):
        self.assertFalse(tool.serial_matches(""))
        self.assertFalse(tool.serial_matches("COM17"))

    def test_partial_go(self):
        status,challenge=self.lines[:2]
        class Port:
            tx=[]
            buf=b""
            in_waiting=0
            def read(self,n):
                reply,self.buf=self.buf[:n],self.buf[n:]
                return reply
            def write(self,data):
                self.tx.append(data)
                if b"status" in data: self.buf=status+b"\n"
                if b"arm " in data: self.buf=challenge+b"\n"
                if b"GO" in data: return 2
                return len(data)
        p=Port()
        s=Session(p,io.BytesIO(),io.StringIO())
        used=[]
        with self.assertRaisesRegex(ValueError,"partial write"):
            s.run("once",lambda _:"ISOLATED 77",lambda:used.append(1))
        self.assertEqual(used,[1])
        self.assertEqual(p.tx[-1],b"\x03")
        self.assertEqual(sum(b"GO" in x for x in p.tx),1)

    def test_default_verify(self):
        with patch.object(tool.sys,"argv",["deploy.py"]),patch.object(tool,"hardware") as mock:
            tool.main()
            mock.assert_not_called()


if __name__=="__main__":
    unittest.main(verbosity=2)
