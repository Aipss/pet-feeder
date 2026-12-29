"""Run against an isolated export of Task B VIS05, with synthetic serial chunks only."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent/'windows'))
import vis05_capture as rx
from w2_test import V4, S1, STAT, PLAN, MSG
import analyze_latency as lat
import behavior_stats as bs
from test_addendum import d1


class Compatibility(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_full(self):
        raw = b'ESP-ROM: synthetic\r\n\xff\x00\nI (1) W2: BOOT reset=1 watchdog=0\r\n'
        raw += (V4+'\r\n'+PLAN+'\r\n').encode() + d1(3100,42).replace(b'245123',b'210000')
        raw += ('\n'.join([S1, STAT, MSG])+'\n@V4 incomplete').encode()
        out = self.base/'full'
        rx.record(out, (raw[i:i+7] for i in range(0,len(raw),7)), {'source':'SYNTHETIC'})
        self.assertEqual(raw,(out/'monitor.log').read_bytes())
        manifest = json.loads((out/'capture.json').read_text())
        self.assertTrue(manifest['boot_marker_seen'])
        self.assertEqual(manifest['raw_sha256'],rx.sha(raw))
        self.assertEqual(set(manifest['parsed_counts']),{'@D1','@V4','@S1','MSG','STAT','PLAN','BOOT'})
        metrics = {r['metric_ms']:r['mean'] for r in lat.analyze(out/'monitor.log',out/'timing')}
        self.assertEqual([metrics[k] for k in ('T_model','T_visual','T_frame','T_post_inference','T_fusion')],
                         [210,220,241,21,None])
        bs.measure(out/'timing/V4.csv',out/'behavior')
        self.assertEqual(bs.read(out/'behavior/behavior_summary.csv')[0]['EATING'],'1')

    def test_core(self):
        line = d1(3100,0).split()
        line[8:15] = b'0 0 0 0 -1 -1 -1'.split()
        out = self.base/'core'
        rx.record(out,[b' '.join(line)+b'\r\n'],{'source':'SYNTHETIC'})
        rows,kind = lat.parse(out/'monitor.log',None)
        self.assertEqual(kind,'D1')
        self.assertIsNone(rows[0]['model_ms'])
        self.assertFalse(rows[0]['vision_valid'])

    def test_interrupted(self):
        def chunks():
            yield b'partial\x00'
            raise OSError()
        out = self.base/'partial'
        with self.assertRaises(OSError):
            rx.record(out,chunks(),{'source':'SYNTHETIC'})
        self.assertEqual((out/'monitor.log').read_bytes(),b'partial\x00')
        self.assertFalse(json.loads((out/'capture.json').read_text())['complete'])

    def test_binding(self):
        m = dict(profile='FULL',git_commit='synthetic',firmware_version='synthetic',app_file_sha256='a',
                 app_file_bytes=100,flash_offset=65536,readback_length=100,partition_sha256='p',
                 embedded_digest='d',classification='PRIVATE')
        r = dict(m,action='install',nvs_unchanged_before_reset=True,readback_sha256='a')
        self.assertEqual(rx.binding(m,r)['profile'],'FULL')
        for k in ('profile','git_commit','readback_length','readback_sha256','firmware_version'):
            with self.assertRaises(ValueError):
                rx.binding(m,dict(r,**{k:'wrong'}))


if __name__ == '__main__':
    unittest.main()
