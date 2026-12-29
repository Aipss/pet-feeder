"""VIS03 offline reader. No serial, network or non-standard packages."""
import argparse, collections, csv, json, math, re, statistics, struct, sys, zlib
from pathlib import Path

NAMES="""schema_version boot_id session_id seq frame_id failure captured_ms inference_completed_ms
roi_completed_ms vision_published_ms evaluated_ms behavior_completed_ms cat_us dog_us fusion_us
vision_valid vision_reason roi_hit presence bowl_sample_ms bowl_bits bowl_raw_valid bowl_calibrated
bowl_weight_valid bowl_stable bowl_calibration_rev bowl_error hopper_sample_ms hopper_bits hopper_rev
hopper_calibrated confirmed_at net_confirmed a ar b br delta_bits dropped_records""".split()
STATES=['UNKNOWN','NOT_EATING','EATING']
WHY='Valid Session Time Sequence Vision VisionStale WeightStale Skew Raw Calibration Tare Weight NonFinite Range Unstable Interference Window Step'.split()
D1="""ms heap psram drops pin1 pin2 frame vv presence roi reason capture infer score
h hv hs hc hrev hms hraw b bv bs bc brev bms braw rtemp rrh rv rms ttemp trh tv tms""".split()
def fp(n):
    return struct.unpack('<f',struct.pack('<I',n))[0]
def f32(g):
    return struct.unpack('<f',struct.pack('<f',g))[0]
def write(path,rows,fields=None):
    if not rows and not fields:return
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def parse_b3(line):
    body,crc=line.rsplit(' ',1)
    if len(crc)!=8 or int(crc,16)!=zlib.crc32(body.encode('ascii')):raise ValueError('CRC')
    parts=body.split()[1:]
    if len(parts)!=len(NAMES):raise ValueError('length')
    r=dict(zip(NAMES,map(int,parts)))
    if r['schema_version']!=1 or any(r[k] not in (0,1) for k in
        'vision_valid roi_hit bowl_raw_valid bowl_calibrated bowl_weight_valid bowl_stable hopper_calibrated net_confirmed'.split()):
        raise ValueError('flags')
    for k,n in [('presence',3),('a',3),('b',3),('ar',len(WHY)),('br',len(WHY)),('failure',5),('vision_reason',15)]:
        if not 0<=r[k]<n:raise ValueError('enum')
    for k in 'frame_id boot_id session_id seq dropped_records'.split():
        if not 0<=r[k]<2**32:raise ValueError('id')
    for k in ['bowl','hopper']:
        r[k+'_weight_g']=fp(r[k+'_bits'])
    r.update(vision_bowl_skew_ms=r['bowl_sample_ms']-r['captured_ms'] if min(r['bowl_sample_ms'],r['captured_ms'])>=0 else None,
             net_confirmation_source='OPERATOR_EMPTY_SESSION' if r['net_confirmed'] else 'NONE',
             delta_g=fp(r['delta_bits']) if r['b'] and r['presence']==2 else None)
    for k in 'ab':
        r['rule_'+k+'_state']=STATES[r[k]]
        r['rule_'+k+'_reason']=WHY[r[k+'r']]
        r['rule_'+k+'_valid']=int(r[k]!=0)
    return r

class Reference:
    """Independent float32 replay of the frozen tracker."""
    def __init__(self):
        self.last=None
        self.q=[]
        self.slot=0
        self.recent=None
    def apply(self,r,installed_proxy=None):
        if r['failure']: self.__init__()
        p=self.last
        now,t,s,g=r['evaluated_ms'],r['captured_ms'],r['bowl_sample_ms'],r['bowl_weight_g']
        net=0<=r['confirmed_at']<=now<r['confirmed_at']+1500000 and r['bowl_calibration_rev']==12 and r['hopper_rev']==7 and r['bowl_calibrated'] and r['hopper_calibrated']
        if installed_proxy is not None:net=installed_proxy
        def bad(k):
            self.q=[]
            return (0,k,0,k,None)
        step=(r['frame_id']-p['frame_id'])%2**32 if p else 1
        if r['failure'] or not r['vision_valid'] or not r['presence']:return bad(4)
        if min(t,s)<0 or max(t,s)>now or (p and any(r[k]<p[k] for k in ('evaluated_ms','captured_ms','bowl_sample_ms'))):return bad(2)
        if p and (step>=2**31 or (not step and (t!=p['captured_ms'] or r['presence']!=p['presence']))):return bad(3)
        if now-t>=2000:return bad(5)
        if now-s>=750:return bad(6)
        if abs(t-s)>750:return bad(7)
        if not r['bowl_raw_valid'] or r['bowl_error']!=2:return bad(8)
        if not r['bowl_calibrated']:return bad(9)
        if not net:return bad(10)
        if not r['bowl_weight_valid']:return bad(11)
        if not math.isfinite(g):return bad(12)
        if not 0<=g<=100000:return bad(13)
        if not r['bowl_stable']:return bad(14)
        if p and s==p['bowl_sample_ms'] and g!=p['bowl_weight_g']:return bad(3)
        self.last=r
        if r['presence']!=2:
            self.q=[]
            return 1,0,1,0,None
        a=2 if g<5 else 1
        if not p or p['presence']!=2 or step>1 or p['bowl_calibration_rev']!=r['bowl_calibration_rev'] or s-p['bowl_sample_ms']>1500 or t-p['captured_ms']>=2000:self.q=[]
        if self.q and not -4<=f32(g-p['bowl_weight_g'])<=.75:
            self.q=[]
            return a,0,0,17,None
        best=501
        drop=None
        for u,x in self.q:
            dist=abs(s-u-3000)
            if dist<best:best,drop=dist,f32(x-g)
        if not self.q or s-self.recent>=400:
            if not self.q:self.slot=0
            if len(self.q)<10:self.q.append((s,g))
            else:self.q[self.slot]=(s,g)
            self.slot=(self.slot+1)%10
            self.recent=s
        if drop is None:return a,0,0,16,None
        return a,0,2 if drop>=2 else 1,0,drop

def readlog(path,stream=None):
    stats=collections.Counter()
    frames=[]; d1=[];legacy=[]
    prior=None; segment=0; last_d=None;ds=0
    seen=set(); broken=False
    if stream is None and path.stat().st_size>256*1024**2:raise ValueError('文件超过 256 MiB，请按完整会话分段')
    with (stream if stream is not None else path.open('rb')) as f:
        for i,raw in enumerate(f,1):
            if len(raw)>4096 or not raw.endswith(b'\n'):
                stats['truncated_or_oversize']+=1
                if raw.startswith(b'@B3 '): broken=True
                continue
            line=raw.decode('utf-8','replace').strip()
            try:
                if line.startswith('@D1 '):
                    p=line.split()
                    if len(p)!=len(D1)+2 or p[-1]!='#':raise ValueError('D1')
                    d={k:(float(x) if k in 'h b score rtemp rrh ttemp trh'.split() else int(x)) for k,x in zip(D1,p[1:-1])}
                    if last_d and d['ms']<last_d['ms']:ds+=1;stats['d1_time_reset']+=1
                    d.update(line=i,segment=ds,repeat=int(bool(last_d and ds==last_d['segment'] and d['frame']==last_d['frame'])),
                             skew_ms=d['bms']-d['capture'] if min(d['capture'],d['bms'])>=0 else None)
                    d['aligned_candidate']=int(bool(d['vv'] and d['bv'] and d['bc'] and d['bs'] and d['brev']==12 and d['hrev']==7 and
                        d['skew_ms'] is not None and abs(d['skew_ms'])<=750 and
                        0<=d['ms']-d['capture']<2000 and 0<=d['ms']-d['bms']<750 and math.isfinite(d['b']) and d['b']>=0))
                    if any(d[k] not in (0,1) for k in ('vv','roi','bv','bc','bs','hv','hc','hs','pin1','pin2')) or d['presence'] not in (0,1,2):
                        raise ValueError('D1 flags')
                    if d['pin1'] or d['pin2'] or not d['presence']:d['aligned_candidate']=0
                    d['behavior']='UNKNOWN'
                    stats['d1_repeated_frame']+=d['repeat']
                    last_d=d;d1.append(d);continue
                if line.startswith('@B3X '):stats['invalidations']+=1;continue
                m=re.search(r'I \((\d+)\) (?:weighing: DATA (hopper|bowl)|vision: frame=(\d+)) ',line)
                if m:
                    kv=dict(re.findall(r'(\w+)=(-?[\d.]+|nan)\b',line[m.start():]))
                    legacy.append(dict(line=i,log_ms=int(m[1]),channel=m[2] or 'vision',frame=m[3],
                        sample_ms=kv.get('sample_time_ms'),grams=kv.get('weight_g'),stable=kv.get('stable'),
                        cal_rev=kv.get('calibration_revision'),presence=kv.get('presence'),behavior='UNKNOWN'))
                    continue
                if not line.startswith('@B3 '):continue
                r=parse_b3(line)
            except (ValueError,OverflowError,struct.error):
                stats['damaged']+=1
                if line.startswith('@B3 '):broken=True
                continue
            key=(r['boot_id'],r['session_id'])
            if not prior or key!=prior:
                if prior:stats['new_session']+=1
                prior=key;segment+=1;last=None;ref=Reference();seen=set();broken=False
            if r['seq'] in seen:stats['duplicate']+=1;continue
            if last:
                step=(r['seq']-last['seq'])%2**32
                if step>=2**31:stats['out_of_order']+=1;continue
                if step>1:stats['missing_records']+=step-1;broken=True
                if r['evaluated_ms']<last['evaluated_ms']:stats['time_rollback']+=1;broken=True
                if r['dropped_records']>last['dropped_records']:stats['reported_drops']+=r['dropped_records']-last['dropped_records']
                if not r['failure']:
                    gap=(r['frame_id']-last['frame_id'])%2**32
                    if gap==0:stats['duplicate_frame']+=1;broken=True
                    elif gap>=2**31:stats['frame_rollback']+=1;broken=True
                    elif gap>1:stats['missing_frames']+=gap-1;broken=True
                if r['bowl_sample_ms']==last['bowl_sample_ms']:stats['reused_bowl']+=1
                if 0<=r['bowl_sample_ms']<last['bowl_sample_ms']:stats['bowl_rollback']+=1;broken=True
                if 0<=r['captured_ms']<last['captured_ms']:stats['capture_rollback']+=1;broken=True
            else:
                stats['reported_drops']+=r['dropped_records']
                if r['seq']!=1:stats['partial_start']+=1;broken=True
            seen.add(r['seq'])
            times=[r[k] for k in ('captured_ms','inference_completed_ms','roi_completed_ms','vision_published_ms','evaluated_ms','behavior_completed_ms')]
            if not r['failure'] and (min(times)<0 or times!=sorted(times)):
                stats['bad_timing']+=1;broken=True
            if broken:ref=Reference()
            r.update(segment=segment,line=i,source_gap=int(broken),cold=int(r['seq']==1),
                     comparable=int(not broken and (not last or last['comparable'] or last['failure'])))
            if r['failure']:stats['failures']+=1
            a,ar,b,br,delta=ref.apply(r)
            expected_net=int(0<=r['confirmed_at']<=r['evaluated_ms']<r['confirmed_at']+1500000 and
                             r['bowl_calibration_rev']==12 and r['hopper_rev']==7 and r['bowl_calibrated'] and r['hopper_calibrated'])
            if r['net_confirmed']!=expected_net:stats['net_mismatch']+=1
            r.update(offline_a=STATES[a],offline_b=STATES[b],
                match_a=int((a,ar)==(r['a'],r['ar'])),
                match_b=int((b,br,delta)==(r['b'],r['br'],r['delta_g'])))
            if r['vision_bowl_skew_ms'] is not None and abs(r['vision_bowl_skew_ms'])>750:stats['skew_exceeded']+=1
            r['sample_id']='%s-%s-%s-%s'%(*key,segment,r['seq'])
            frames.append(r);last=r;broken=False
    stats.update(frames=len(frames),d1=len(d1),legacy=len(legacy))
    return frames,d1,legacy,stats

def percentile(values,p):
    a=sorted(values)
    j=p*(len(a)-1)
    i=int(j)
    return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(j-i)

def latency(rows,annotations=()):
    groups=collections.defaultdict(lambda:collections.defaultdict(list))
    events=[]
    episode=None
    recent=[]
    def close(end):
        nonlocal episode
        if not episode:return
        start=episode['start']
        for label,key,base in [('vision_confirm','present','start'),('A_response','A','start'),
                               ('B_response','B','start'),('A_low_ready','A','low'),
                               ('B_delta_ready','B','delta')]:
            since=episode.get(base)
            val=episode.get(key)
            if since is None:continue
            dt=val-since if val is not None and val>=since else None
            groups[episode['group']][label].append((dt,int(dt is None and end-since>5000)))
        events.append(dict(episode,end=end))
        episode=None
    prev=None
    for r in rows:
        group=(r['segment'],'cold' if r['cold'] else 'warm')
        ok=not r['failure'] and r['vision_valid'] and not r['source_gap']
        if not prev or r['segment']!=prev['segment'] or not ok or r['captured_ms']-prev['captured_ms']>=2000:
            if prev:close(prev['behavior_completed_ms'])
            recent=[]
        prev=r
        for name,x in [('cat',r['cat_us']/1000),('dog',r['dog_us']/1000),
                       ('model',(r['cat_us']+r['dog_us'])/1000),
                       ('frame',r['behavior_completed_ms']-r['captured_ms']),
                       ('fusion',r['fusion_us']/1000)]:
            groups[group][name].append((x if ok and x>=0 else None,0))
        if not ok:continue
        recent=(recent+[r])[-5:]
        if not episode and r['roi_hit']:
            episode={'start':r['captured_ms'],'group':group,'first_id':r['sample_id']}
        if not episode:continue
        if r['presence']==2:
            episode.setdefault('present',r['vision_published_ms'])
            if r['a'] and r['bowl_weight_g']<5:
                episode.setdefault('low',max(episode['start'],r['bowl_sample_ms'],episode['present']))
            if r['b']==2:
                episode.setdefault('delta',max(episode['start'],r['bowl_sample_ms'],episode['present']))
            for rule in 'ab':
                if r[rule]==2:episode.setdefault(rule.upper(),r['behavior_completed_ms'])
        elif 'present' in episode or not any(v['roi_hit'] for v in recent):
            close(r['behavior_completed_ms'])
    if prev:close(prev['behavior_completed_ms'])
    # Optional independently synchronized, bounded eating bouts.
    lookup={r['sample_id']:r for r in rows}
    extra=[]
    for item in annotations:
        if not (item.get('onset_ms') or item.get('end_ms')):continue
        anchor=lookup[item['sample_id']]
        lo,hi=int(item['onset_ms']),int(item['end_ms'])
        if item['eating_label']!='EATING' or not 0<=lo<=anchor['captured_ms']<=hi:
            raise ValueError('人工进食区间与锚帧不符')
        part=[x for x in rows if x['segment']==anchor['segment'] and x['captured_ms']>=0]
        span=[x for x in part if lo<=x['captured_ms']<=hi]
        complete=part[0]['captured_ms']<=lo and part[-1]['behavior_completed_ms']>=hi and not any(x['source_gap'] for x in span)
        for k in 'ab':
            metric=k.upper()+'_from_annotation'
            if metric not in extra:extra.append(metric)
            dt=next((x['behavior_completed_ms']-lo for x in span if x[k]==2 and x['behavior_completed_ms']<=hi),None) if complete else None
            groups[(anchor['segment'],'cold' if span[0]['cold'] else 'warm')][metric].append(
                (dt,int(complete and dt is None and hi-lo>5000)))
    result=[]
    for seg in sorted({r['segment'] for r in rows}):
        for mode in ('cold','warm'):
            for name in 'cat dog model frame fusion vision_confirm A_response B_response A_low_ready B_delta_ready'.split()+extra:
                vals=groups[seg,mode][name]
                good=[v for v,t in vals if v is not None]
                result.append(dict(segment=seg,phase=mode,metric_ms=name,N=len(good),
                    mean=statistics.mean(good) if good else None,median=statistics.median(good) if good else None,
                    P95=percentile(good,.95) if good else None,P99=percentile(good,.99) if good else None,
                    maximum=max(good,default=None),over5000=sum(v>5000 for v in good),
                    invalid_or_censored=len(vals)-len(good),observed_timeout=sum(t for _,t in vals)))
    return result,events

def empty_stats(rows,d1,span):
    seg,lo,hi=map(int,span.split(':'))
    if lo>hi:raise ValueError('空碗区间错误')
    values={};reason=collections.Counter();count=valid=0
    if rows:
        for r in rows:
            if r['segment']!=seg or not lo<=r['bowl_sample_ms']<=hi:continue
            count+=1
            valid+=r['rule_a_valid']
            if not r['a']:reason[r['rule_a_reason']]+=1
            if r['bowl_raw_valid'] and r['bowl_calibrated'] and r['bowl_weight_valid'] and math.isfinite(r['bowl_weight_g']):
                values[r['bowl_sample_ms']]=(r['bowl_weight_g'],r['bowl_stable'])
    else:
        for r in d1:
            if r['segment']!=seg or not lo<=r['bms']<=hi:continue
            count+=1
            if r['bc'] and r['bv'] and math.isfinite(r['b']):values[r['bms']]=(r['b'],r['bs'])
    a=[v[0] for v in values.values()]
    if not a:raise ValueError('人工指定空碗区间内无有效称重')
    return dict(samples=len(a),mean=statistics.mean(a),std=statistics.stdev(a) if len(a)>1 else None,
        minimum=min(a),maximum=max(a),negative_ratio=sum(x<0 for x in a)/len(a),
        stable_ratio=sum(v[1] for v in values.values())/len(a),observations=count,
        valid_A_ratio=valid/count if rows else None,unknown_A=dict(reason),
        **{'P%02d'%p:percentile(a,p/100) for p in [1,5,95,99]})

def plot(rows,path,kind):
    # SVG is local, uses no scripts and embeds no images.
    out=['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="470">',
         '<rect width="100%" height="100%" fill="#f7fafc"/>',
         '<text x="24" y="32" font-size="20">VIS03 / '+kind+' / device time (s)</text>']
    rows=rows[:20000]
    t=rows[0]['evaluated_ms'];span=max(1,rows[-1]['evaluated_ms']-t)
    for j,(key,label) in enumerate([('presence','ROI 0? 1out 2in'),('bowl_weight_g','Bowl g'),('a','Rule A 0? 1N 2E'),('b','Rule B 0? 1N 2E')]):
        a=[r[key] for r in rows if math.isfinite(r[key])]
        m,M=(min(a),max(a)) if j==1 and a else (0,2)
        y=130+j*97
        out.append(f'<text x="15" y="{y-30}">{label}</text><path d="M160 {y}H1070" stroke="#b5c6cb"/>')
        out.append(f'<text x="138" y="{y-65}" text-anchor="end">{M:.2f}</text><text x="138" y="{y}">{m:.2f}</text>')
        for r in rows:
            if not math.isfinite(r[key]):continue
            x=160+910*(r['evaluated_ms']-t)/span
            yy=y-65*(r[key]-m)/(M-m or 1)
            out.append(f'<circle cx="{x:.1f}" cy="{yy:.1f}" r="2" fill="#087e83"/>')
    for j in range(6):
        out.append(f'<text x="{160+j*182}" y="454" text-anchor="middle">{(t+span*j/5)/1000:.2f}</text>')
    path.write_text('\n'.join(out+['</svg>']),encoding='utf8')

def run(path,out,kind,empty=None,truth=None):
    rows,d1,legacy,stats=readlog(path)
    with path.open('rb') as src:
        if src.read(32).startswith(b'# SYNTHETIC'):kind='SYNTHETIC'
    if not (rows or d1 or legacy):raise ValueError('无可解析的 B3、D1 或历史记录')
    out.mkdir(parents=True,exist_ok=False)
    report=dict(source=kind,counts=dict(stats),rule_output_counts={},independent_truth=False)
    if rows:
        for r in rows:r['source']=kind
        report['max_recorded_drops']=max(r['dropped_records'] for r in rows)
        report['A_unknown_reasons']=dict(collections.Counter(r['rule_a_reason'] for r in rows if not r['a']))
        report['B_unknown_reasons']=dict(collections.Counter(r['rule_b_reason'] for r in rows if not r['b']))
        write(out/'frames.csv',rows)
        for k in 'ab':
            c=[r for r in rows if r['comparable']]
            report['rule_output_counts'][k]=dict(collections.Counter(r['rule_'+k+'_state'] for r in rows))
            report['agreement_'+k]={'matched':sum(x['match_'+k] for x in c),'compared':len(c)}
        times,episodes=latency(rows)
        write(out/'latency.csv',times)
        write(out/'episodes.csv',episodes,'group first_id start present low delta A B end'.split())
        for seg in sorted(set(r['segment'] for r in rows)):
            plot([r for r in rows if r['segment']==seg],out/f'timeline-{seg}.svg',kind)
        fields='sample_id frame_index timestamp source_video_id animal_id scene_id pet_present pet_in_roi eating_label lighting_condition lux annotator split onset_ms end_ms notes'.split()
        write(out/'labels.csv',[dict(sample_id=r['sample_id'],frame_index=r['frame_id'],timestamp=r['captured_ms']) for r in rows],fields)
        if truth:
            if kind!='REAL_PET_BEHAVIOR':raise ValueError('仅接受独立真实行为标签')
            from evaluate import evaluate
            with truth.open(encoding='utf-8-sig') as f:labels=list(csv.DictReader(f))
            byid={r['sample_id']:r for r in rows}
            if not labels or any(r['sample_id'] not in byid or not r.get('annotator') or not r.get('source_video_id') for r in labels):
                raise ValueError('标签必须可追溯到独立标注人、原视频和当前样本')
            for k in 'ab':
                pred=out/f'pred_{k}.csv'
                write(pred,[dict(sample_id=x['sample_id'],prediction=byid[x['sample_id']]['rule_'+k+'_state']) for x in labels])
                evaluate(truth,pred,out/f'eval_{k}')
            write(out/'latency.csv',latency(rows,labels)[0])
            report['independent_truth']=True
    if d1:
        write(out/'D1.csv',d1)
        report['d1_alignment_candidates']=sum(int(t['aligned_candidate'] and not t['repeat']) for t in d1)
        report['d1_model_only']=[]
        for seg in sorted({t['segment'] for t in d1}):
            x=[t['infer']/1000 for t in d1 if t['segment']==seg and not t['repeat'] and t['vv'] and t['infer']>=0]
            if x:report['d1_model_only'].append(dict(segment=seg,N=len(x),mean=statistics.mean(x),
                median=statistics.median(x),P95=percentile(x,.95),P99=percentile(x,.99),
                maximum=max(x),over5000=sum(v>5000 for v in x)))
    if truth and not rows:raise ValueError('行为评估要求 B3 记录')
    if legacy:write(out/'legacy.csv',legacy)
    if empty:report['operator_identified_empty']=empty_stats(rows,d1,empty)
    (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report

def check():
    r,d,l,c=readlog(Path(__file__).with_name('synthetic.txt'))
    if len(r)!=36 or any(not x['match_a'] or not x['match_b'] for x in r) or c['failures']!=3:
        raise ValueError('合成夹具复算失败')
    print('离线自检通过 SYNTHETIC 36 帧，未访问串口。')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('command',nargs='?',default='verify',choices=['verify','parse','replay','analyze','export'])
    p.add_argument('file',nargs='?',type=Path)
    p.add_argument('output',nargs='?',type=Path)
    p.add_argument('--source',choices=['REAL_HARDWARE','REAL_PET_BEHAVIOR','MANUAL_WEIGHT_TRANSFER','SCREEN_OR_PHOTO_STIMULUS','HYBRID_REPLAY','SYNTHETIC','UNVERIFIED'],default='UNVERIFIED')
    p.add_argument('--empty',help='人工确认的 segment:start_ms:end_ms')
    p.add_argument('--truth',type=Path)
    args=p.parse_args()
    try:
        if args.command=='verify':check()
        elif not args.file or not args.output:p.error('请指定输入文件和不存在的输出目录')
        else:print('离线处理完成',run(args.file,args.output,args.source,args.empty,args.truth))
    except (OSError,ValueError,KeyError,ImportError) as err:sys.exit('处理失败：'+str(err))
