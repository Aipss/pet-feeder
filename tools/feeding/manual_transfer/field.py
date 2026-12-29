"""Manual transfer only. Serial transport lives in the explicit Windows UI."""
import csv
import json
import math
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path
from statistics import mean

if not Path(__file__).with_name('data.py').is_file():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'demo01'))
from data import Decoder

PAIR = 'seconds h b hms bms hv bv hs bs hc bc hrev brev'.split()
FIELDS = ('trial_id session_id kind start_timestamp end_timestamp hopper_start_g '
          'hopper_end_g bowl_start_g bowl_end_g hopper_loss_g bowl_gain_g target_g '
          'target_error_g abs_error_g balance_residual_g valid_sample_count estimator '
          'stable_window_ms quality_status failure_reason operator_note start_ms end_ms').split()
TTL = 2.5

def stamp():
    return datetime.now().astimezone().isoformat(timespec='milliseconds')

def endpoint(points):
    if len(points) != 3 or not all(p['hs'] and p['bs'] for p in points):
        return None
    span = min(points[-1][k]-points[0][k] for k in ('hms','bms'))
    if span < 1800:
        return None
    values = [[p[k] for p in points] for k in ('h','b')]
    if any(max(v)-min(v)>1 for v in values):
        return None
    return [round(mean(v),6) for v in values] + [span]

class Recorder:
    def __init__(self, root, source, replay_id=None):
        self.id = replay_id or uuid.uuid4().hex
        self.path = Path(root)/self.id
        self.path.mkdir(parents=True)
        self.source = source
        self.phase = 'WAIT'
        self.message = '等待 Rev7/12 有效双路数据'
        self.last = self.trial = self.result = None
        self.pending = {}
        self.samples = {}
        self.decoder = Decoder()
        self.window = []
        self.buf = b''
        self.seq = 0
        self.cutoff = -1
        self.locked = False
        self.offsets = {}
        self.files = []
        self.passed = {'A':0,'B':0}
        for name,fields in [('pairs',PAIR),('results',FIELDS)]:
            f=(self.path/(name+'.csv')).open('x',encoding='utf-8-sig',newline='')
            self.files.append(f)
            writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
            writer.writeheader()
            setattr(self,name,writer)
        self.log=(self.path/'events.jsonl').open('x',encoding='utf8')
        self.raw=(self.path/'rx.bin').open('xb')
        self.files += [self.log,self.raw]
        (self.path/'session.json').write_text(json.dumps(dict(session_id=self.id,source=source)),encoding='utf8')
        self.flush()

    def flush(self):
        for f in self.files:
            f.flush()

    def close(self):
        for f in self.files:
            f.close()
        summarize(self.path/'results.csv',self.path/'summary.csv')

    def event(self, op, t, value='', wall=None):
        self.wall=wall or stamp()
        self.t=t
        if op=='rx':
            self.raw.write(value)
            self.raw.flush()
            value=value.hex()
        self.log.write(json.dumps([op,t,value,self.wall],ensure_ascii=False)+'\n')
        self.log.flush()
        if self.last and t-self.last['seconds']>TTL:
            self.fail('STALE')
        if self.trial and t-self.trial['start_ms']/1000>180:
            self.fail('TIMEOUT')
        if op=='start':
            if self.trial:
                self.message='已有实验，不能重复开始'
                return
            kind,note=value
            self.seq+=1
            self.trial=dict(trial_id=self.seq,session_id=self.id,kind=kind,
                operator_note="'"+note if note else '',target_g=20,start_timestamp=self.wall,
                start_ms=round(t*1000),estimator='E2',valid_sample_count=0)
            if self.locked or not self.last or kind not in ('A','B'):
                return self.fail('NOT_READY')
            self.phase='BASE'
            self.arm()
        elif op=='done' and self.phase=='MOVE':
            self.phase='FINAL'
            self.arm()
        elif op in ('disconnect','abort','fault'):
            self.fail(op.upper())
        elif op=='rx':
            self.buf+=bytes.fromhex(value)
            while b'\n' in self.buf:
                raw,self.buf=self.buf.split(b'\n',1)
                if len(raw)>4096:
                    self.fail('OVERSIZE')
                    continue
                self.line(raw.decode('utf8','replace').strip())
            if len(self.buf)>4096:
                self.buf=b''
                self.fail('OVERSIZE')
        self.flush()

    def arm(self):
        self.window=[]
        self.pending.clear()
        # Discard reports already in transit around the operator's click.
        self.cutoff=self.t+1.5
        self.message='手离开两秤，等待新的稳定窗口'

    def fail(self, reason):
        self.pending.clear()
        self.window=[]
        self.last=None
        self.phase='WAIT'
        self.message=reason
        if self.trial:
            self.finish('FAILED',reason)

    def finish(self,status,reason):
        self.trial.update(end_timestamp=self.wall,end_ms=round(self.t*1000),
                          quality_status=status,failure_reason=reason)
        self.results.writerow(self.trial)
        self.result=self.trial
        if status=='PASS':
            self.passed[self.trial['kind']]+=1
        self.trial=None
        self.phase='WAIT'
        self.message=status+' '+reason
        self.flush()

    def line(self,s):
        is_d1=s.startswith('@D1 ')
        if s.startswith(('@R2 ','@B ')):
            if re.search(r'\bfault=1\b|\ben=1\b|\bGPIO1=1\b',s):
                self.locked=True
                self.fail('DEVICE_FAULT')
            return
        m=re.search(r'weighing: DATA (hopper|bowl) ',s)
        if not m and not is_d1:
            return
        if self.locked:
            return
        if not self.decoder.feed(s,self.t):
            return self.fail('DECODE')
        d=self.decoder.d
        if is_d1 and d.get('fault'):
            self.locked=True
            return self.fail('DEVICE_FAULT')
        if not is_d1 and not re.search(r'\braw_valid=1\b',s):
            return self.fail('RAW_INVALID')
        for k in ('hb' if is_d1 else m[1][0]):
            rev=d[k+'rev']
            ms=d[k+'ms']
            if rev!={'h':7,'b':12}[k]:
                self.locked=True
                return self.fail('REVISION')
            if not (d[k+'v']==d[k+'c']==1 and d[k+'s'] in (0,1) and
                    d[k] is not None and math.isfinite(d[k]) and ms>=0):
                return self.fail('INVALID')
            delta=d['ms']-ms
            self.offsets[k]=min(self.offsets.get(k,delta),delta)
            if (is_d1 and not 0<=delta<750) or delta-self.offsets[k]>=750:
                return self.fail('AGE')
            prev=self.samples.get(k)
            if prev is not None:
                if ms<prev:
                    self.locked=True
                    return self.fail('ROLLBACK')
                if ms==prev:
                    continue
                if ms-prev>2500:
                    self.fail('GAP')
            self.samples[k]=ms
            self.pending[k]=({k+a:d[k+a] for a in ('','ms','s','v','c','rev')},self.t)
        if len(self.pending)!=2:
            return
        (h,ht),(b,bt)=self.pending['h'],self.pending['b']
        self.pending.clear()
        if abs(h['hms']-b['bms'])>250 or abs(ht-bt)>.75:
            return self.fail('SKEW')
        p=dict(seconds=round(self.t,6),**h,**b)
        self.pairs.writerow(p)
        self.last=p
        if self.trial is None:
            self.message='双路有效，请核对余粮、碗容量和量程'
            return
        self.trial['valid_sample_count']+=1
        if self.phase=='MOVE' or min(ht,bt)<=self.cutoff:
            return
        if is_d1:
            # At 400 ms, three consecutive reports cannot span 1.8 s.
            # Check all intermediate samples; average only three spaced reports.
            self.trial['estimator']='E2-D1'
            self.window=(self.window+[p])[-16:]
            w=self.window
            while len(w)>3 and min(p[k]-w[1][k] for k in ('hms','bms'))>=1800:
                w.pop(0)
            if len(w)<3 or not all(q['hs'] and q['bs'] for q in w):
                return
            for k in ('h','b'):
                values=[q[k] for q in w]
                if max(values)-min(values)>1:
                    return
            middle=min(w[1:-1],key=lambda q:abs(2*q['hms']-p['hms']-w[0]['hms']))
            x=endpoint([w[0],middle,p])
        else:
            self.window=(self.window+[p])[-3:]
            x=endpoint(self.window)
        if not x:
            return
        h,b,span=x
        r=self.trial
        if self.phase=='BASE':
            if h<25 or b<0:
                return self.fail('CHECK_STOCK_OR_ZERO')
            r.update(hopper_start_g=h,bowl_start_g=b,stable_window_ms=span)
            self.phase='MOVE'
            self.message='人工转移，完成并松手后确认'
            return
        loss=round(r['hopper_start_g']-h,6)
        gain=round(b-r['bowl_start_g'],6)
        error=round(gain-20,6)
        diff=round(loss-gain,6)
        r.update(hopper_end_g=h,bowl_end_g=b,hopper_loss_g=loss,bowl_gain_g=gain,
                 target_error_g=error,abs_error_g=abs(error),balance_residual_g=diff,
                 stable_window_ms=min(span,r['stable_window_ms']))
        reason=('NO_TRANSFER' if min(loss,gain)<1 else 'IMBALANCE' if abs(diff)>3 else
                'TARGET' if r['kind']=='A' and abs(error)>2 else '')
        self.finish('REVIEW' if reason else 'PASS',reason)

def summarize(source,dest):
    with source.open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    with dest.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['kind','attempted','passed','measured','failed','review','mae_g','mean_abs_residual_g'])
        for kind in ('A','B'):
            group=[x for x in rows if x['kind']==kind]
            measured=[x for x in group if x['abs_error_g']]
            counts=[sum(x['quality_status']==k for x in group) for k in ('PASS','FAILED','REVIEW')]
            stats=[mean(abs(float(x[k])) for x in measured) if measured else ''
                   for k in ('abs_error_g','balance_residual_g')]
            w.writerow([kind,len(group),counts[0],len(measured),*counts[1:],*stats])

def recover(folder):
    """Idempotent derived output. Never append a second copy to live results."""
    import tempfile
    path=Path(folder)
    meta=json.loads((path/'session.json').read_text(encoding='utf8'))
    if not re.fullmatch('[a-f0-9]{32}',meta['session_id']):
        raise ValueError('Invalid session ID')
    with tempfile.TemporaryDirectory(dir=path) as tmp:
        r=Recorder(tmp,meta['source'],meta['session_id'])
        try:
            with (path/'events.jsonl').open('rb') as events:
                for line in events:
                    if not line.endswith(b'\n'):
                        break
                    op,t,value,wall=json.loads(line)
                    r.event(op,t,bytes.fromhex(value) if op=='rx' else value,wall)
            if r.trial:
                r.fail('MISSING_ENDPOINT')
        finally:
            r.close()
        for name in ('pairs','results','summary'):
            (r.path/(name+'.csv')).replace(path/('recovered_'+name+'.csv'))
    return path/'recovered_results.csv'
