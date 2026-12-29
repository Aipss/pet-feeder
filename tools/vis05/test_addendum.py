"""Only synthetic protocol examples. No hardware."""
import unittest,tempfile,json,zipfile
from pathlib import Path
import analyze_latency as lat
import behavior_stats as bs
import discover_w1 as w
def d1(t,f):
    return f'@D1 {t} 79000 100000 0 0 0 {f} 1 2 1 0 {t-300} 245123 0.88 110 1 1 1 7 {t-50} -537333 1 1 1 1 12 {t-60} 455000 23 55 1 {t-100} 24 56 1 {t-120} #\n'.encode()

class Extra(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name)

    def test_monitor(self):
        p=self.p/'sim.log'
        v=b'@V4 7 1 1 1000 1250 1253 1150 4.990000 1 1 12 1110 50.00 1 1 7 1 1 1 1 1 2 0 0 16 0 0 0 #\n'
        p.write_bytes(v+d1(1300,1)+v+b'@V4 bad\n')
        out=self.p/'a'
        x={z['metric_ms']:z['mean'] for z in lat.analyze(p,out)}
        self.assertEqual(json.loads((out/'quality.json').read_text())['malformed'],1)
        self.assertEqual(x['signed_skew_ms'],-150)
        self.assertEqual(x['absolute_skew_ms'],150)
        self.assertEqual(x['T_model'],245.123)
        self.assertEqual(x['T_visual'],250)
        self.assertEqual(x['T_frame'],253)
        self.assertEqual(x['T_post_inference'],3)
        self.assertIsNone(x['T_fusion'])
        bs.measure(out/'V4.csv',self.p/'b')
        r=bs.read(self.p/'b/behavior_summary.csv')
        self.assertEqual((r[0]['EATING'],r[1]['UNKNOWN']),('1','1'))
        p.write_bytes(v+d1(1300,2))
        self.assertNotIn('model_us',lat.parse(p,None)[0][0])

    def test_windows(self):
        p=self.p/'data.jsonl'
        rows=[]
        for i in range(10):
            t=1000+i*500
            rows.append(dict(frame_id=i,captured_ms=t,inference_completed_ms=t+250,vision_published_ms=t+251,
                fusion_started_ms=t+253,behavior_completed_ms=t+254,bowl_sample_ms=t+100,vision_valid=1,
                roi_hit=1,presence=2,behavior_valid=1,bowl_weight_g=8 if i<6 else 4,
                rule_a_state='NOT_EATING' if i<6 else 'EATING',rule_b_reason='Window' if i<6 or i==9 else 'Valid',
                rule_b_state='UNKNOWN' if i<6 or i==9 else 'NOT_EATING' if i==6 else 'EATING'))
        p.write_text('\n'.join(map(json.dumps,rows)))
        x={z['metric_ms']:z['mean'] for z in lat.analyze(p,self.p/'t')}
        self.assertEqual(x['T_B_window_accumulation'],3000)
        self.assertEqual(x['T_B_valid_to_positive'],500)
        self.assertEqual(x['T_B_ready_fusion'],1)
        self.assertEqual(x['T_A_ready_to_positive'],154)
        self.assertEqual(json.loads((self.p/'t/quality.json').read_text())['B_reaccumulations'],1)

    def test_discovery(self):
        root=self.p/'raw';root.mkdir()
        p=root/'FIELD_bad.zip'
        with zipfile.ZipFile(p,'w') as z:z.writestr('summary.json','{}')
        a=w.discover(root,self.p/'a',expected={p.name:'0'*64})['sessions'][0]
        self.assertIn('external checksum',a['error'])
        b=w.discover(root,self.p/'b',expected={p.name:w.checksum(p)})['sessions'][0]
        self.assertEqual(b['status'],'REJECTED')
        self.assertEqual(b['verification'],'EXTERNAL_SHA256_MATCH')
