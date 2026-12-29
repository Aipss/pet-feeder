from pathlib import Path
import tempfile, unittest, os, sys, json, zlib, csv
import analysis as a
sample=Path(__file__).with_name('synthetic.txt')
lines=[x for x in sample.read_bytes().splitlines(keepends=True) if x.startswith(b'@B3 ')]
def edit(line,**changes):
    parts=line.decode().split()
    for k,v in changes.items():parts[a.NAMES.index(k)+1]=str(v)
    b=' '.join(parts[:-1]).encode()
    return b+b' %08x\n'%zlib.crc32(b)
def d1(t,f,b=1):
    return f'@D1 {t} 79000 100000 0 0 0 {f} 1 2 1 0 {t-300} 245123 0.88 110 1 1 1 7 {t-50} -537333 {b} 1 1 1 12 {t-60} 455000 23.42 55 1 {t-100} 24.31 56 1 {t-120} #\n'.encode()

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/'中文 目录'
        self.p.mkdir()
    def parse(self,*chunks):
        p=self.p/'rx.bin'
        p.write_bytes(b''.join(chunks))
        return a.readlog(p)
    def test_short_crc(self):
        r,_,_,s=self.parse(lines[0],b'@B3 1 broken\n',lines[1].replace(b' 101 ',b' 109 '),lines[2][:15])
        self.assertEqual((len(r),s['damaged'],s['truncated_or_oversize']),(1,2,1))
    def test_reboot(self):
        r,_,_,s=self.parse(lines[0],lines[1],edit(lines[0],boot_id=102))
        self.assertEqual((s['new_session'],r[-1]['segment']),(1,2))
    def test_dropped_and_reordered(self):
        r,_,_,s=self.parse(lines[0],lines[0],edit(lines[2],dropped_records=1),lines[1])
        self.assertEqual([s[k] for k in ('duplicate','missing_frames','missing_records','out_of_order','reported_drops')],[1]*5)
        self.assertFalse(r[-1]['comparable'])
    def test_clock(self):
        _,_,_,s=self.parse(lines[0],edit(lines[1],captured_ms=0,bowl_sample_ms=50,evaluated_ms=3))
        for k in ('time_rollback','bowl_rollback','capture_rollback','bad_timing'):self.assertEqual(s[k],1)
    def test_skew(self):
        _,_,_,s=self.parse(lines[0],edit(lines[1],bowl_sample_ms=1))
        self.assertEqual(s['skew_exceeded'],1)
    def test_mismatch(self):
        r,_,_,_=self.parse(edit(lines[0],a=2))
        self.assertFalse(r[0]['match_a'])
    def test_time(self):
        r,_,_,s=a.readlog(sample)
        self.assertEqual(s['failures'],3)
        self.assertTrue(all(t['match_a'] and t['match_b'] for t in r))
        metrics,events=a.latency(r)
        t={x['metric_ms']:x for x in metrics if x['phase']=='warm'}
        self.assertEqual(t['A_response']['over5000'],1)
        self.assertEqual(t['A_low_ready']['mean'],103)
        self.assertEqual(t['model']['mean'],245)
        self.assertEqual(t['B_response']['mean'],6693)
        self.assertEqual(t['A_response']['invalid_or_censored'],1)
    def test_onset(self):
        r,_,_,_=a.readlog(sample)
        x=next(t for t in r if t['a']==2)
        times,_=a.latency(r,[dict(sample_id=x['sample_id'],eating_label='EATING',
            onset_ms=x['captured_ms'],end_ms=x['behavior_completed_ms'])])
        self.assertEqual(next(t['mean'] for t in times if t['metric_ms']=='A_from_annotation' and t['N']),253)
    def test_d1_only(self):
        _,d,_,s=self.parse(d1(1000,1,-.1),d1(1400,1),d1(1800,2,0),d1(900,1))
        self.assertEqual((s['d1_repeated_frame'],s['d1_time_reset']),(1,1))
        self.assertEqual(a.empty_stats([],d,'0:0:2000')['negative_ratio'],1/3)
        self.assertEqual(d[0]['behavior'],'UNKNOWN')
    def test_no_fake_labels(self):
        with self.assertRaises(ValueError):a.run(sample,self.p/'no','REAL_PET_BEHAVIOR',truth=self.p/'x.csv')
    def test_unicode(self):
        self.parse(*lines)
        report=a.run(self.p/'rx.bin',self.p/'输出 目录','SYNTHETIC')
        self.assertEqual(report['agreement_b']['matched'],36)
    @unittest.skipUnless(os.environ.get('D'),'D02 checkout required')
    def test_d02_recorder(self):
        sys.path.insert(0,os.environ['D']+'/wt/tools/feeding/manual_transfer')
        from field import Recorder
        rec=Recorder(self.p,'SYNTHETIC')
        stream=b''
        try:
            for j in range(10):
                part=d1(1000+j*400,j+1)+lines[j]+b'@B3X 2000 10 #\n'
                stream+=part
                rec.event('rx',1+j*.4,part[:18])
                rec.event('rx',1+j*.4+.01,part[18:])
            self.assertFalse(rec.locked)
            self.assertIsNotNone(rec.last)
        finally:rec.close()
        self.assertEqual((rec.path/'rx.bin').read_bytes(),stream)
        r,d,l,s=a.readlog(rec.path/'rx.bin')
        self.assertEqual((len(r),len(d),s['invalidations']),(10,10,10))
        with (rec.path/'pairs.csv').open(encoding='utf-8-sig') as f:self.assertEqual(len(list(csv.DictReader(f))),10)
if __name__=='__main__':unittest.main(verbosity=2)
