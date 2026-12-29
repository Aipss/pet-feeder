"""Offline W1 inspector. Only allow-listed members are read, never extracted."""
import argparse,collections,csv,hashlib,io,json,math,re,stat,statistics,subprocess,zipfile
from pathlib import Path
import analysis as v

BASE=set('input.jsonl events.jsonl telemetry.jsonl pairs.csv segments.csv statistics.csv manual.csv summary.json SHA256SUMS'.split())
def allowed(n):
    return n in BASE or n in ('raw.bin','rx.bin') or re.fullmatch(
        r'frame_\d+_\d+\.jpg|(?:Bowl|Hopper|trial\d+_[hb]|\d+_(?:low[1-5]|static|decrease|hopper))\.svg',n)
def require(cond,msg):
    if not cond:raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def load(p):
    require(not p.is_symlink(),'symlink')
    cap=256*1024**2
    if p.is_file() and p.name in ('raw.bin','rx.bin'):
        require(p.stat().st_size<=cap,'size')
        return {'raw.bin':p.read_bytes()},{}
    if p.is_dir():
        files={q.name:q for q in p.iterdir() if allowed(q.name)}
        require(all(not q.is_symlink() and q.is_file() for q in files.values()),'unsafe file')
        require(sum(q.stat().st_size for q in files.values())<=cap,'size')
        data={n:q.read_bytes() for n,q in files.items()}
    else:
        require(p.suffix.lower()=='.zip' and p.stat().st_size<=cap,'expected W1 ZIP')
        with zipfile.ZipFile(p) as z:
            info=z.infolist()
            require(len(info)<=10000 and len(set(z.namelist()))==len(info) and sum(q.file_size for q in info)<=cap,'duplicate/size')
            require(all(allowed(q.filename) and q.orig_filename==q.filename and not stat.S_ISLNK(q.external_attr>>16)
                        and not q.flag_bits&1 for q in info),'unsafe member')
            data={q.filename:z.read(q) for q in info}
    require(BASE<=data.keys() and len({'raw.bin','rx.bin'}&data.keys())==1,'incomplete session')
    sums={}
    for line in data.pop('SHA256SUMS').decode('utf-8-sig').splitlines():
        h,n=line.split('  ',1)
        require(n not in sums and re.fullmatch('[0-9a-f]{64}',h),'bad manifest')
        sums[n]=h
    for n,b in data.items():require(digest(b)==sums.get(n),'checksum '+n)
    if 'rx.bin' in data:data['raw.bin']=data.pop('rx.bin')
    return data,json.loads(data['summary.json'])
def dist(a):
    x=[y for y in a if y is not None and math.isfinite(y)]
    if not x:return dict(N=0)
    return dict(N=len(x),mean=statistics.mean(x),median=statistics.median(x),
        std=statistics.stdev(x) if len(x)>1 else None,min=min(x),max=max(x),
        **{'P%02d'%k:v.percentile(x,k/100) for k in (1,5,95,99)})
def ratio(a,b):return a/b if b else None
def lines(d,name):return [json.loads(x) for x in d.get(name,b'').splitlines() if x.strip()]
def table(d,name):return list(csv.DictReader(io.StringIO(d.get(name,b'').decode('utf-8-sig'))))
def write(out,n,rows,fields):
    v.write(out/(n+'.csv'),rows,list(dict.fromkeys(fields.split()+[k for r in rows for k in r])))
def photos(raw):
    parts=None; found=collections.Counter(); bad=0
    for line in io.BytesIO(raw):
        if not line.startswith(b'@J '):continue
        try:
            _,i,p,n,b=line.split();i,p,n=map(int,(i,p,n))
            if p==0:parts=(i,n,bytearray())
            require(parts and parts[:2]==(i,n) and 0<n<=32768 and p==len(parts[2]),'offset')
            parts[2].extend(bytes.fromhex(b.decode()))
            if len(parts[2])>=n:
                buf=parts[2]
                require(len(buf)==n and buf.startswith(b'\xff\xd8') and buf.endswith(b'\xff\xd9'),'jpeg')
                found[i,digest(buf)]+=1;parts=None
        except (ValueError,UnicodeError):bad+=1;parts=None
    return found,bad+int(parts is not None)

def screen(r):
    if r['duplicate']:return 'REPEATED_FRAME'
    if r['fault']:return 'HOLD'
    if not r['vv'] or r['presence'] not in (1,2):return 'VISION'
    if r['capture']<0 or not 0<=r['ms']-r['capture']<2000:return 'VISION_TIME'
    if r['bms']<0 or not 0<=r['ms']-r['bms']<750:return 'BOWL_TIME'
    if abs(r['skew'])>750:return 'SKEW'
    if not r['bowl_ok']:return 'BOWL'
    if not r['bs']:return 'UNSTABLE'
    if not 0<=r['b']<=100000:return 'RANGE'
    if r['b']==5:return 'DISPLAY_5_UNCERTAIN'
    return ''
def normalize(d,s):
    raw=d['raw.bin']
    b3,rawrows,_,c=v.readlog(None,io.BytesIO(raw))
    tele=lines(d,'telemetry.jsonl')
    events=lines(d,'events.jsonl')
    phases=table(d,'segments.csv')
    source=s.get('source','UNVERIFIED')
    require(source in ('FIELD','SIMULATION','REPLAY','SYNTHETIC','UNVERIFIED'),'source')
    if 'summary.json' in d:
        require(source!='UNVERIFIED' and len(tele)==len(rawrows)==s['reports'],'telemetry/raw report count')
    rows=[];last=None;epoch=0;hold=False;ids=set();seen=set()
    for i,m in enumerate(rawrows):
        raw={k:m[k] for k in v.D1}
        raw['infer']=raw['infer']/1000 if raw['infer']>=0 else None
        for k in raw:
            if raw[k] is not None and not math.isfinite(raw[k]):raw[k]=None
        if raw['score'] is not None and raw['score']<0:raw['score']=None
        present=raw['presence']==2 if raw['vv'] and raw['presence'] in (1,2) else None
        if tele:
            t=tele[i]
            ids.add(t['session_id'])
            require(len(ids)==1 and t['source']==source and t['units']=='g' and t['schema_version']=='D02.1','session/schema')
            require(re.fullmatch(r'[A-Za-z0-9_-]+',t['session_id']) and (source!='FIELD' or t['session_id'].startswith('FIELD_')),'session id')
            for k,x in raw.items():require(t[k]==x,'D1 mismatch '+str(i)+' '+k)
            for k,alias in zip('ms frame capture bms b bv bs brev'.split(),'timestamp_ms frame_id captured_ms bowl_sample_ms bowl_weight_g bowl_valid bowl_stable bowl_revision'.split()):
                require(t[alias]==raw[k],'alias '+alias)
            require(t['present']==present,'presence')
        else:t={}
        require(0<=raw['frame']<2**32 and all(-1<=raw[k]<2**63 for k in ('ms','hms','bms','capture')),'clock/frame')
        if tele:
            require(isinstance(t['sec'],(float,int)) and math.isfinite(t['sec']) and
                    (not last or last['sec']<=t['sec']),'invalid session time')
        r=dict(raw,source=source,session_id=t.get('session_id'),boot_id=t.get('boot_id'),
               inference_completed_ms=t.get('inference_completed_ms'),sec=t.get('sec'),phase=t.get('segment','unknown'),
               report=i,present=present,valid=t.get('valid'),stable=t.get('stable'),b_ok=t.get('b_ok'),skew=raw['bms']-raw['capture'])
        require(re.fullmatch('idle|unknown|static|low[1-5]|decrease|move|settle',r['phase']),'phase')
        back=bool(last and any(r[k]<last[k] for k in ('ms','hms','bms','frame','capture')))
        if last and last['bms']==r['bms'] and r['bv'] and last['bv'] and last['b']!=r['b']:
            hold=True
        if back:epoch+=1;seen.clear()
        hold=hold or back or bool(r['pin1'] or r['pin2'] or r['brev']!=12 or r['hrev']!=7)
        r.update(epoch=epoch,rollback=back,fault=hold,duplicate=r['frame'] in seen,
            gap=max(0,r['frame']-last['frame']-1) if last and not back else 0,
            bowl_ok=bool(r['bv'] and r['bc'] and r['brev']==12 and r['b'] is not None and
                         -8388608<r['braw']<8388607 and r['bms']>=0 and 0<=r['ms']-r['bms']<750))
        r['reason4']=screen(r)
        r['precision_uncertain']=r['b']==5
        seen.add(r['frame']);rows.append(r);last=r
    return source,rows,b3,events,phases,dict(c)

def replay(rows,enabled,oracle):
    ref=v.Reference();requests=[];answers=[]
    for r in rows:
        r.update(a=0,bstate=0,clear=False,delta=None)
        if r['duplicate']:continue
        ok=enabled and not r['reason4']
        reset=not ok or r['gap']>0 or r['rollback']
        had=bool(ref.q)
        if reset:ref=v.Reference()
        g=v.f32(r['b']) if ok else 0
        requests.append(f"{int(reset)} {int(ok)} {r['presence']} {r['frame']} {r['ms']} {r['capture']} {r['bms']} {g}")
        if ok:
            x=dict(failure=0,frame_id=r['frame'],evaluated_ms=r['ms'],captured_ms=r['capture'],
                   bowl_sample_ms=r['bms'],bowl_weight_g=g,confirmed_at=-1,vision_valid=True,
                   presence=r['presence'],bowl_raw_valid=True,bowl_error=2,bowl_calibrated=True,
                   bowl_weight_valid=True,bowl_stable=True,bowl_calibration_rev=r['brev'])
            a,ar,b,br,delta=ref.apply(x,installed_proxy=ok)
            r.update(a=a,bstate=b,delta=delta,ar=v.WHY[ar],br=v.WHY[br])
        else:r['ar']=r['br']=r['reason4'] or 'NO_INSTALLATION_EVIDENCE'
        r['clear']=had and (reset or not ref.q or len(ref.q)==1)
        answers.append((r['a'],r['bstate']))
    if oracle:
        out=subprocess.run([str(oracle.resolve())],input='\n'.join(requests)+'\n',text=True,
                           timeout=45,capture_output=True,check=True)
        require([tuple(map(int,x.split())) for x in out.stdout.splitlines()]==answers,'C++ disagreement')
        return len(answers)

def phase_stats(rows):
    samples={}
    for r in rows:samples.setdefault((r['epoch'],r['bms']),r)
    rr=list(samples.values())
    good=[r for r in rr if r['bowl_ok']]
    gs=[r['b'] for r in good]
    frames=[r for r in rows if not r['duplicate']]
    runs=[];recovered=[];steps=[];drops=[];cross=0
    start=last=None;window=[]
    for r in rr:
        t=r['bms']
        if last and (last['epoch']!=r['epoch'] or not 0<t-last['bms']<=1500):
            if start is not None:runs.append(last['bms']-start)
            start=last=None;window=[]
        if not r['bowl_ok']:
            if start is not None:runs.append(last['bms']-start)
            start=last=None;window=[];continue
        if last:
            steps.append(t-last['bms'])
            cross+=int((last['b']<5)!=(r['b']<5))
        if r['b']<0:
            if start is None:start=t
        elif start is not None:
            runs.append(last['bms']-start);recovered.append(t-start);start=None
        if r['bs'] and r['b']>=0:
            window=[q for q in window if t-q['bms']<=3500]
            pts=[q for q in window if t-q['bms']>=2500]
            if pts:drops.append(round(min(pts,key=lambda q:abs(t-q['bms']-3000))['b']-r['b'],5))
            window.append(r)
        else:window=[]
        last=r
    if start is not None:runs.append(last['bms']-start)
    n=len(gs)
    result=dict(reports=len(rows),samples=len(rr),valid_ratio=ratio(n,len(rr)),stable_ratio=ratio(sum(r['bs'] for r in good),n),
        negative_ratio=ratio(sum(g<0 for g in gs),n),longest_negative_ms=max(runs,default=0) if gs else None,
        recovery_ms=dist(recovered),below5_display=ratio(sum(g<5 for g in gs),n),
        ge5_display=ratio(sum(g>=5 for g in gs),n),display5=gs.count(5),display_crossings=cross,
        interval_ms=dist(steps),effective_hz=1000/statistics.mean(steps) if steps else None,
        net_decrease_g=gs[0]-gs[-1] if n>=2 else None,drop3_g=dist(drops),
        windows_ge2=sum(x>=2 for x in drops),unstable=sum(not r['bs'] for r in good),
        clears=sum(r['clear'] for r in frames),unique_frames=len(frames),
        **dist(gs))
    for k in ('a','bstate'):
        states=[v.STATES[r[k]] for r in frames]
        result[k+'_coverage']=ratio(sum(bool(r[k]) for r in frames),len(frames))
        result[k+'_states']=dict(collections.Counter(states))
        result[k+'_changes']=sum(x!=y for x,y in zip(states,states[1:]))
        result[k+'_unknown']=dict(collections.Counter(r['ar' if k=='a' else 'br'] for r in frames if not r[k]))
    return result

def analyze(p,out,installed=False,oracle=None,fixture=False):
    d,s=load(p)
    source,rows,b3,events,phases,counts=normalize(d,s)
    require(rows or b3,'no usable telemetry')
    if fixture or d['raw.bin'].startswith(b'# SYNTHETIC') or any(
        'SYNTHETIC' in r['session_id'] for r in rows if r['session_id']):source='SYNTHETIC'
    kind={'FIELD':'REAL_FIELD_OFFLINE','SIMULATION':'SYNTHETIC','SYNTHETIC':'SYNTHETIC','REPLAY':'HYBRID'}.get(source,'UNVERIFIED')
    enabled=installed and kind in ('REAL_FIELD_OFFLINE','SYNTHETIC')
    matched=replay(rows,enabled,oracle)
    frames=[r for r in rows if not r['duplicate']]
    for r in rows:
        r['evidence']=kind
        r['source']=source
    info=dict(source=source,evidence=kind,manifest_verified=bool(s),raw_sha256=digest(d['raw.bin']),
              session_id=rows[0]['session_id'] if rows else None,counts=counts,events=len(events),
              installation_asserted=enabled,cpp_compared=matched,strict_D1='UNKNOWN',
              repeated=len(rows)-len(frames),frame_gaps=sum(r['gap'] for r in rows),
              rollbacks=sum(r['rollback'] for r in rows),epochs=[],stages=[],transfers=[])
    info['collector_hold']=s.get('hold')
    info['D1_decode_errors']=s.get('decode_errors')
    info['assumptions']=['D1 report time is the decision clock, not inference completion',
        'Use the first report per vision frame; no backfill from future reports',
        'Missing boot ID, raw_valid, calibration status, net confirmation and behavior completion in D02.1',
        'Offline only: valid calibrated Rev12, plausible ADC and independent fixed installation assertion',
        'Displayed grams rounded, 5.00 excluded; B deltas near 2g are estimates',
        'No animal ground truth; no online behavior accuracy inferred']
    info['events_hold']=sum(str(ev.get('event','')).startswith('HOLD') for ev in events)
    info['device_drop_delta']=sum(max(0,b['drops']-a['drops']) for a,b in zip(rows,rows[1:]) if a['epoch']==b['epoch'])
    for epoch in sorted({r['epoch'] for r in rows}):
        sub=[r for r in rows if r['epoch']==epoch]
        f=[r for r in sub if not r['duplicate'] and r['vv'] and r['capture']>=0 and 0<=r['ms']-r['capture']<2000]
        times=[r['infer'] for r in f if r['infer'] is not None]
        info['epochs'].append(dict(epoch=epoch,model_ms=dist(times),over5000=sum(x>5000 for x in times),
            observed_fps=ratio(1000*(len(f)-1),f[-1]['capture']-f[0]['capture']) if len(f)>1 else None,
            valid_frames=len(f),skew_ms=dist([r['skew'] for r in f if r['bowl_ok']]),**phase_stats(sub)))
    for q in phases:
        tag=q['segment']
        require(re.fullmatch('static|low[1-5]|decrease|move|settle',tag),'segment')
        lo,hi=float(q['start']),float(q['end'])
        sub=[r for r in rows if r['phase']==tag and lo<=r['sec']<=hi]
        require(re.fullmatch('[A-Z_]+',q['status']),'status')
        for epoch in sorted({r['epoch'] for r in sub} or {None},key=str):
            info['stages'].append(dict(phase=tag,status=q['status'],start=lo,end=hi,epoch=epoch,
                event_end=any(x['event']==tag+' '+q['status'] and x['sec']==hi for x in events),
                **phase_stats([r for r in sub if r['epoch']==epoch])))
    for q in table(d,'manual.csv'):
        lo,hi=float(q['start']),float(q['end'])
        sub=[r for r in frames if lo<=r['sec']<=hi]
        failure=next((r for r in sub if not r['a']),None)
        recover=next((r for r in sub if failure and r['ms']>failure['ms'] and r['a']),None)
        info['transfers'].append(dict(trial=int(q['trial']),status=q['status'],first_invalid_ms=failure and failure['ms'],
            next_valid_ms=recover and recover['ms'],unknown=sum(not r['a'] for r in sub),frames=len(sub)))
    jpeg,bad=photos(d['raw.bin']);index=[]
    for n,b in d.items():
        m=re.fullmatch(r'frame_(\d+)_(\d+)\.jpg',n)
        if not m:continue
        i,t=map(int,m.groups());h=digest(b)
        hits=[r for r in rows if r['frame']==i]
        linked=len(hits)==1 and jpeg[i,h]==1 and info['rollbacks']==0
        index.append(dict(filename=n,sha256=h,frame_id=i,session_ms=t,matched=linked,stimulus='UNVERIFIED',
                          **{k:hits[0][k] if linked else None for k in 'capture roi present b infer phase'.split()}))
    info.update(raw_jpeg=sum(jpeg.values()),bad_jpeg=bad,indexed=len(index))
    in_dir=p if p.is_dir() else p.parent
    if p.is_dir() or p.name in ('raw.bin','rx.bin') and (in_dir/'SHA256SUMS').exists():
        require(not out.resolve().is_relative_to(in_dir.resolve()),'output inside input')
    out.mkdir(exist_ok=False)
    write(out,'frames',rows,'report session_id epoch frame')
    write(out,'alignment',[{k:r[k] for k in 'report frame epoch duplicate gap rollback ms capture bms skew reason4 valid stable bowl_ok'.split()} for r in rows],'report frame')
    write(out,'segments',[{k:json.dumps(x) if isinstance(x,dict) else x for k,x in r.items()} for r in info['stages']],'phase status')
    write(out,'image_index',index,'filename sha256 frame_id matched')
    unknown=[]
    for k,key in [('a','a'),('b','bstate')]:
        records=[]
        for r in frames:
            records.append(dict(mode='STRICT_REPLAY',evidence=kind,id=r['report'],state='UNKNOWN',reason='D1_MISSING_RAW_VALID_AND_CONFIRMATION'))
            records.append(dict(mode='FIELD_OFFLINE_INFERENCE' if kind=='REAL_FIELD_OFFLINE' else kind,
                evidence=kind,id=r['report'],state=v.STATES[r[key]],reason=r[k+'r']))
        for r in b3:
            good=r['comparable'] and r['match_'+k]
            records.append(dict(mode='STRICT_REPLAY',evidence='REAL_DEVICE' if source=='FIELD' else kind,id=r['sample_id'],
                state=r['offline_'+k] if good else 'UNKNOWN',reason=r['rule_'+k+'_reason'] if good else 'GAP_OR_MISMATCH'))
        write(out,'rule_'+k+'_replay',records,'mode evidence id state reason')
        unknown.extend(dict(rule=k,mode=a,reason=b,N=n) for (a,b),n in collections.Counter(
            (r['mode'],r['reason']) for r in records if r['state']=='UNKNOWN').items())
    write(out,'unknown_reasons',unknown,'rule mode reason N')
    if b3:
        for x in b3:x['evidence']='REAL_DEVICE' if source=='FIELD' else kind
        info['B3_strict']={}
        for k in 'ab':
            valid=sum(bool(x[k] and x['comparable'] and x['match_'+k]) for x in b3)
            info['B3_strict'][k]=dict(valid=valid,N=len(b3),coverage=valid/len(b3))
        write(out,'B3',b3,'sample_id')
        write(out,'B3_latency',v.latency(b3)[0],'segment')
        info['timing_priority']='B3'
    for e in info['epochs']:
        series=[dict(evaluated_ms=r['ms'],bowl_weight_g=r['b'] if r['b'] is not None else math.nan,
                     presence=r['presence'] if r['vv'] else 0,a=r['a'],b=r['bstate']) for r in rows if r['epoch']==e['epoch']]
        if len(series)>1:v.plot(series,out/f"reports-{e['epoch']}.svg",kind+' D1 report time')
    (out/'summary.json').write_text(json.dumps(info,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    return info
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('input',type=Path)
    arg.add_argument('-o','--output',type=Path)
    arg.add_argument('--installed',action='store_true',help='Independent attestation of fixed, calibrated bowl for the whole session')
    arg.add_argument('--oracle',type=Path)
    a=arg.parse_args()
    p=a.input
    dest=a.output or (p.parent.with_name(p.parent.name+'-VIS04') if p.name in ('raw.bin','rx.bin') and
                      (p.parent/'SHA256SUMS').exists() else p.with_name(p.stem+'-VIS04'))
    try:
        info=analyze(p,dest,a.installed,a.oracle)
        print('离线分析完成',info['evidence'],dest)
    except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile,subprocess.SubprocessError) as exc:
        raise SystemExit('离线校验或分析失败 '+str(exc))
