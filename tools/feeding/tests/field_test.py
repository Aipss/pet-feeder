"""No ports. Synthetic fixtures are kept in temporary directories."""
import csv
import os
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'manual_transfer'))
from field import Recorder, recover, endpoint
from collect import connect, receive

def packet(ms,h=150,b=3,stable=1,rev=12,valid=1,one=False,skew=0):
    buf=[]
    for name,g,v,t in [('hopper',h,7,ms),('bowl',b,rev,ms+skew)]:
        if name=='bowl' and one:continue
        buf.append(f'I ({ms+970}) weighing: DATA {name} raw=0 filtered_raw=0 weight_g={g} raw_valid=1 weight_valid={valid} stable={stable} calibrated=1 sample_time_ms={t} calibration_revision={v} error=0\n')
    return ''.join(buf).encode()

class Fake:
    written=0
    def Serial(self,**kw):
        assert not any(kw[k] for k in ['xonxoff','rtscts','dsrdtr'])
        return self
    def open(self):
        assert not self.dtr and not self.rts
    def read(self,n):return packet(1000)
    def write(self,x):
        self.written+=len(x)
        raise AssertionError('write forbidden')

class Trials(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r=Recorder(tmp.name,'SYNTHETIC')
        self.addCleanup(self.r.close)
        self.t=0
        self.feed()
    def feed(self,h=150,b=3,n=1,ms=None,**kw):
        for _ in range(n):
            self.t+=1
            self.r.event('rx',self.t,packet(ms if ms is not None else self.t*1000,h,b,**kw))
    def begin(self,h=150,b=3,kind='A'):
        self.r.event('start',self.t,[kind,'fixture'])
        self.feed(h,b,4)
        self.assertEqual(self.r.phase,'MOVE')
    def done(self,h=130,b=23):
        self.r.event('done',self.t)
        self.feed(h,b,4)
    def test_five(self):
        for i in range(5):
            h,b=150-20*i,3+20*i
            self.begin(h,b)
            self.feed(h-20,b)
            self.assertEqual(self.r.phase,'MOVE')
            self.done(h-20,b+20)
            self.assertEqual(self.r.result['target_error_g'],0)
        self.assertEqual(self.r.passed,{'A':5,'B':0})
        self.r.close()
        a=recover(self.r.path)
        data=a.read_bytes()
        self.assertEqual(data,(self.r.path/'results.csv').read_bytes())
        self.assertEqual(data,recover(self.r.path).read_bytes())
    def test_natural(self):
        self.begin(kind='B');self.done(140,13)
        self.assertEqual(self.r.passed['B'],1)
    def test_touch(self):
        self.begin();self.r.event('done',self.t)
        self.feed(130,90,3,stable=0);self.feed(130,23,2)
        self.assertEqual(self.r.phase,'FINAL')
        self.feed(130,23)
        self.assertEqual(self.r.result['quality_status'],'PASS')
    def test_single(self):
        self.begin();self.feed(n=3,one=True)
        self.assertEqual(self.r.result['failure_reason'],'STALE')
    def test_frozen(self):
        self.begin();self.feed(n=3,ms=self.t*1000)
        self.assertEqual(self.r.result['failure_reason'],'STALE')
    def test_unknown_rev(self):
        self.begin();self.feed(rev=0)
        self.assertTrue(self.r.locked)
    def test_wrong_rev(self):
        self.begin();self.feed(rev=11)
        self.assertEqual(self.r.result['failure_reason'],'REVISION')
    def test_missing_field(self):
        self.begin();self.r.event('rx',6,packet(6000).replace(b'calibration_revision',b'missing'))
        self.assertEqual(self.r.result['failure_reason'],'DECODE')
    def test_invalid(self):
        self.begin();self.feed(valid=0)
        self.assertEqual(self.r.result['failure_reason'],'INVALID')
    def test_rollback(self):
        self.begin();self.feed(ms=4990)
        self.assertTrue(self.r.locked)
    def test_skew(self):
        self.begin();self.feed(skew=251)
        self.assertEqual(self.r.result['failure_reason'],'SKEW')
    def test_imbalance(self):
        self.begin();self.done(125,23)
        self.assertEqual(self.r.result['failure_reason'],'IMBALANCE')
    def test_interrupted(self):
        self.begin();self.r.close()
        with (self.r.path/'events.jsonl').open('ab') as f:f.write(b'[1,')
        self.assertIn('MISSING_ENDPOINT',recover(self.r.path).read_text(encoding='utf8'))
    def test_abort_reject(self):
        self.begin();self.r.event('abort',self.t)
        self.r.event('start',self.t,['A',''])
        self.assertEqual(self.r.result['failure_reason'],'NOT_READY')
    def test_low(self):
        self.r.event('start',self.t,['A','']);self.feed(h=24,n=4)
        self.assertEqual(self.r.result['failure_reason'],'CHECK_STOCK_OR_ZERO')
    def test_timeout(self):
        self.begin();self.r.event('tick',self.t+3)
        self.assertEqual(self.r.result['failure_reason'],'STALE')
    def test_serial(self):
        f=Fake()
        with self.assertRaises(ValueError):connect(f,'')
        p=connect(f,'COM'+str(999))
        receive(p,self.r,1.1)
        self.assertEqual(f.written,0)
        self.assertEqual((self.r.path/'rx.bin').read_bytes(),packet(1000)*2)
    def test_boundary(self):
        self.begin();self.done(132,21)
        self.assertEqual(self.r.result['quality_status'],'PASS')
        self.begin(132,21);self.done(110,43.01)
        self.assertEqual(self.r.result['failure_reason'],'TARGET')
    def test_e2(self):
        p=[dict(hs=1,bs=1,hms=i*1000,bms=i*1000,h=100-i*.1,b=3+i*.4) for i in range(3)]
        self.assertEqual(endpoint(p),[99.9,3.4,2000])
        p[-1]['b']=5
        self.assertIsNone(endpoint(p))
    def test_split(self):
        packet2=packet(2000)
        self.r.event('rx',2,packet2[:23])
        self.r.event('rx',2.01,packet2[23:])
        self.assertEqual(self.r.last['bms'],2000)
    def test_missing_endpoint(self):
        self.begin();self.r.event('disconnect',self.t)
        self.assertEqual(self.r.result['failure_reason'],'DISCONNECT')
    def test_span(self):
        self.assertIsNone(endpoint([]))
    def test_device_fault(self):
        self.begin();self.r.event('rx',6,b'@B status fault=1\n')
        self.assertTrue(self.r.locked)
    @unittest.skipUnless(os.getenv('R3_FILE'),'optional local R3 history')
    def test_r3(self):
        from data import lines
        self.r.close()
        x=Recorder(self.r.path.parent,'OFFLINE_R3')
        try:
            for t,line in lines(Path(os.environ['R3_FILE'])):
                if 'weighing: DATA' in line:x.event('rx',t,(line+'\n').encode())
            with (x.path/'pairs.csv').open(encoding='utf-8-sig') as f:
                a=list(csv.DictReader(f))
            self.assertEqual(len(a),168)
            self.assertTrue(all(r['hrev']=='7' and r['brev']=='12' for r in a))
        finally:x.close()

if __name__=='__main__':unittest.main(verbosity=2)
