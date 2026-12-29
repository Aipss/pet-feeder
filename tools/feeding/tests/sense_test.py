"""Offline DEMO-01 protocol fixture at the 400 ms transmitter cadence."""
import ast
import sys
import tempfile
import unittest
from pathlib import Path

base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'manual_transfer'))
from field import Recorder, recover

# Extract only the pure frame fixture. Do not import the original PTY test.
tree=ast.parse((base.parent/'demo01/test_demo.py').read_text(encoding='utf8'))
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='frame')
exec(compile(ast.Module(body=[fn],type_ignores=[]),'test_demo.py','exec'))

class SenseTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.r=Recorder(folder.name,'SYNTHETIC_D1')
        self.addCleanup(self.r.close)
        self.ms=600
        self.send()
        self.r.event('start',1,['A','fixture'])
    def send(self,h=120,b=2):
        self.ms+=400
        self.r.event('rx',self.ms/1000,(frame(self.ms,h,b)+'\n').encode())
    def test_transfer(self):
        for _ in range(9):self.send()
        self.assertEqual(self.r.phase,'MOVE')
        self.send(100,2)
        self.r.event('done',self.ms/1000)
        for _ in range(9):self.send(100,22)
        self.assertEqual(self.r.result['quality_status'],'PASS')
        self.assertEqual(self.r.result['stable_window_ms'],2000)
        self.r.close()
        self.assertEqual(recover(self.r.path).read_bytes(),(self.r.path/'results.csv').read_bytes())
    def test_excluded_touch(self):
        for _ in range(5):self.send()
        self.send(b=6)
        for _ in range(4):self.send()
        self.assertEqual(self.r.phase,'BASE')
        for _ in range(3):self.send()
        self.assertEqual(self.r.phase,'MOVE')
    def test_pin(self):
        s=frame(1400).replace('100000 0 0 0 ','100000 0 0 1 ')
        self.r.event('rx',1.4,(s+'\n').encode())
        self.assertTrue(self.r.locked)
        self.assertEqual(self.r.result['failure_reason'],'DEVICE_FAULT')

if __name__=='__main__':unittest.main(verbosity=2)
