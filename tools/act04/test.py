import unittest,tempfile,json
from unittest.mock import patch
import bench as b
from pathlib import Path
fixture=b.ROOT/"example.log"
lines=[r for r in fixture.read_bytes().splitlines() if r]
class Tests(unittest.TestCase):
    def test_package(self):
        self.assertEqual(b.verify()["profile"],b.PROFILE)
        self.assertEqual(b.report(fixture)["exchange"],True)
        self.assertTrue(b.report(fixture)["digital_samples_ok"])
    def test_rollback(self):
        self.assertEqual(b.delta(5,0xffffffff),6)
        self.assertRaises(ValueError,b.delta,500,505)
    def test_reset(self):
        d=b.parse(lines[1])
        for key in ["boot","reset","sid","token"]:
            self.assertRaises(ValueError,b.accept,d,dict(d,**{key:d[key]+1}))
    def test_mismatch(self):
        self.assertRaises(ValueError,b.parse,lines[0].replace(b"delta=0",b"delta=1"))
        self.assertRaises(ValueError,b.parse,lines[0][:-2])
    def test_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"rx.log"
            path.write_bytes(b"\n".join(lines[:-1])+b"\n")
            self.assertFalse(b.report(path)["exchange"])
    def test_pulses(self):
        if b.PROFILE==2:return
        d=b.parse(lines[3])
        for k,v in [("e0",[0,0]),("overflow",1),("elapsed",600000),("post",0),("fenced",0),("falls",6),("fence_us",0),("e9",[0,3]),("intact",0)]:
            self.assertFalse(b.analyze(dict(d,**{k:v}))["digital_samples_ok"])
        d.pop("e0")
        self.assertRaises(ValueError,b.analyze,d)
    def test_calibration(self):
        points={"1500":"NEUTRAL_CANDIDATE","1480":"CCW"}
        self.assertFalse(b.calibration(points)["bracketed"])
        points["1520"]="CW"
        self.assertTrue(b.calibration(points)["bracketed"])
        points["1510"]="CCW"
        self.assertRaises(ValueError,b.calibration,points)
    def test_uncertain(self):
        class P:
            in_waiting=0
            def __init__(self):self.w=[];self.r=iter(lines)
            def write(self,x):
                self.w.append(x)
                return 2 if b"GO" in x else len(x)
            def read(self,n):return next(self.r)+b"\n"
        with tempfile.TemporaryDirectory() as tmp,patch.object(b.secrets,"randbelow",return_value=41):
            p=P()
            l=b.Link(p,Path(tmp))
            mark=Path(tmp)/"used"
            self.assertRaises(ValueError,l.run,"test",mark,1000 if b.PROFILE==2 else 1500,lambda _:"GO 77")
            self.assertEqual(l.go,"UNKNOWN")
            self.assertEqual(p.w[-1],b"\x03")
            self.assertTrue(mark.exists())
if __name__=="__main__":unittest.main()
