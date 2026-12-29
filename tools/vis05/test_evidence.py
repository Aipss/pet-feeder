"""Synthetic checks only. No simulated accuracy is saved to the release."""
import csv,json,unittest,tempfile
from pathlib import Path
import annotation as ann
import analyze_latency as lat
import behavior_stats as stats
class Checks(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup);self.d=Path(d.name)
    def test_behavior(self):
        src=self.d/'x.csv'
        rows=[dict(evidence='SYNTHETIC',session_id='q',epoch=0,phase='decrease',frame=i,
             ms=1000+500*i,b=20-.4*i,bms=920+500*i,bs=1,bowl_ok=True,duplicate=False,
             a=1 if i<4 else 0,bstate=0,ar='Unstable',br='Window',clear=False,reason4='') for i in range(13)]
        rows.append(dict(rows[-1],frame=13,ms=20000,a=2))
        rows.append(dict(rows[-1],frame=14,ms=20400,phase='low1',a=1))
        stats.write(src,rows);out=self.d/'analysis';stats.measure(src,out)
        s=stats.read(out/'behavior_summary.csv')
        self.assertAlmostEqual(float(s[0]['weighted_coverage']),4/12)
        self.assertEqual(int(s[0]['longest_unknown_ms']),4000)
        self.assertEqual(len(stats.read(out/'behavior_differences.csv')),5)
        t=stats.read(out/'behavior_transitions.csv')[0]
        self.assertEqual([t['valid_changes'],t['enter_unknown'],t['exit_unknown']],['0','1','0'])
    def test_timing(self):
        p=self.d/'m.jsonl'
        rows=[dict(frame_id=i,seq=i,captured_ms=i*500,cat_us=100000,dog_us=130000,
            inference_completed_ms=i*500+250,vision_published_ms=i*500+251,
            behavior_completed_ms=i*500+253,fusion_us=14,roi_hit=1,presence=2 if i>2 else 1,
            rule_a_state='EATING' if i>2 else 'UNKNOWN',rule_b_state='UNKNOWN') for i in range(1,6)]
        p.write_text('\n'.join(json.dumps(x) for x in rows+[rows[-1]]))
        r=lat.analyze(p,self.d/'t',Path(__file__).with_name('mapping.json'))
        x={u['metric_ms']:u for u in r if u['phase']=='cold'}
        self.assertEqual(x['T_model']['mean'],230)
        self.assertEqual(x['T_capture_to_infer']['mean'],250)
        self.assertEqual(x['T_A_response']['mean'],1253)
        self.assertEqual(x['T_roi_confirm']['mean'],1251)
        self.assertEqual(x['T_B_response']['invalid'],1)
        self.assertEqual(x['T_fusion']['mean'],.014)
        self.assertEqual(json.loads((self.d/'t/quality.json').read_text())['duplicates'],1)
        p.write_text(json.dumps(dict(rows[0],clock='utc')))
        with self.assertRaises(ValueError):lat.analyze(p,self.d/'bad')
    def test_annotation(self):
        ids=[dict(sample_id=str(i)) for i in range(4)]
        labels=[dict(x,independent_label=y,evidence_type='REAL_SCENE' if i==2 else 'REAL_PET',
                 annotation_reason='synthetic unit test',annotator='TEST') for i,(x,y) in enumerate(zip(ids,['EATING','NOT_EATING','NO_PET','EATING']))]
        preds=[dict(x,rule_a_state='EATING',rule_b_state='UNKNOWN') for x in ids[:3]]
        paths=[self.d/n for n in ('idx','labels','pred')]
        for p,r in zip(paths,[ids,labels,preds]):ann.write(p,r)
        ann.score(*paths,self.d/'test')
        r=json.loads((self.d/'test/a/report.json').read_text())
        self.assertEqual((r['n'],r['TP'],r['FP'],r['MISSING']),(3,1,1,1))
        labels[0]['evidence_type']='SCREEN_STIMULUS'
        ann.write(self.d/'bad',labels)
        with self.assertRaises(ValueError):ann.score(paths[0],self.d/'bad',paths[2],self.d/'badout')
if __name__=='__main__':unittest.main(verbosity=2)
