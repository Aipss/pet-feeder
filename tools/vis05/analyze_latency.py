"""Monotonic device timing only. Never consume host or UTC arrival columns."""
from pathlib import Path
import sys,json,csv,argparse,collections,math,statistics
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vis03'))
import analysis as v
def val(r,k):
    try:
        n=float(r[k])
        return n if math.isfinite(n) and n>=0 else None
    except (ValueError,KeyError,TypeError):return None
def diff(a,b):return a-b if a is not None and b is not None and a>=b else None
def parse(p,mapping):
    if p.suffix.lower()=='.bin' or p.suffix=='.log':
        b,d,_,stats=v.readlog(p)
        if b:return b,'B3'
        return [dict(x,session_id='D1',boot_id=x['segment'],frame_id=x['frame'],captured_ms=x['capture'],
                     vision_valid=x['vv'],model_ms=x['infer']/1000 if x['infer']>=0 else None) for x in d],'D1'
    with p.open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f)) if p.suffix=='.csv' else [json.loads(line) for line in f if line.strip()]
    if not rows:raise ValueError('empty')
    if 'metric' in rows[0] and 'run' in rows[0]:
        by={}
        for r in rows:
            if r['run']=='S03' and r['metric'] in ('cat_ms','dog_ms','sum'):
                fr=int(r['index'])
                by.setdefault(fr,dict(frame_id=fr,session_id='S03'))[r['metric'].replace('sum','model_ms')]=float(r['ms'])
        return list(by.values()),'S03'
    if 'infer' in rows[0] and 'vv' in rows[0] and 'bms' in rows[0]:
        return [dict(r,frame_id=r['frame'],captured_ms=r['capture'],vision_valid=r['vv'],model_ms=r['infer']) for r in rows],'D02.1'
    if any(str(x.get('clock','device_monotonic_ms'))!='device_monotonic_ms' for x in rows):
        raise ValueError('non-device timebase')
    if mapping:
        spec=json.loads(mapping.read_text())
        if spec['clock']!='device_monotonic_ms':raise ValueError('device monotonic milliseconds required')
        rows=[{k:r.get(x) for k,x in spec['fields'].items()} for r in rows]
    return rows,'STANDARD'
def analyze(p,out,mapping=None):
    rows,kind=parse(p,mapping)
    if not rows:raise ValueError('no frames')
    buckets=collections.defaultdict(list);counts=collections.Counter();frame_rows=[]
    current=None;prev=None;ep=None;segment=0;seen=set()
    def close():
        nonlocal ep
        if ep:
            for metric in ('T_roi_confirm','T_A_response','T_B_response'):
                t=ep.get(metric)
                if not ep['has_'+metric]:continue
                buckets[ep['key']+(metric,)].append((t,'censored' if t is None else '',t is None and ep['end']-ep['start']>5000))
            ep=None
    for r in rows:
        key=tuple(str(r.get(k) or '') for k in ('session_id','boot_id','epoch','phase'))
        frame=val(r,'frame_id');cap=val(r,'captured_ms');seq=val(r,'seq')
        if frame is None:counts['missing_id']+=1;continue
        fail=bool(val(r,'failure') or val(r,'vision_valid')==0 or val(r,'source_gap'))
        reset=current!=key or (prev and ((cap is not None and prev[1] is not None and cap<prev[1]) or frame<prev[0]))
        if reset:
            if current==key:counts['rollback']+=1
            close();seen=set();prev=None;segment+=1;current=key
        ident=('seq',seq) if seq is not None else ('frame',frame)
        if ident in seen:counts['duplicates']+=1;continue
        seen.add(ident)
        if prev and (frame-prev[0]!=1 or (cap is not None and prev[1] is not None and cap-prev[1]>=2000)):
            counts['gaps']+=1;close()
        prev=(frame,cap)
        phase='cold' if seq==1 or val(r,'cold')==1 else 'ongoing'
        g=(segment,phase)
        inf=val(r,'inference_completed_ms');done=val(r,'behavior_completed_ms');pub=val(r,'vision_published_ms')
        times=[x for x in (cap,inf,pub,done) if x is not None]
        if times!=sorted(times):fail=True;counts['invalid_clock']+=1
        def ms(k):return val(r,k+'_us')/1000 if val(r,k+'_us') is not None else val(r,k+'_ms')
        cat,dog=ms('cat'),ms('dog')
        model=cat+dog if cat is not None and dog is not None else ms('model')
        metrics=dict(T_cat=cat,T_dog=dog,T_model=model,T_fusion=ms('fusion'),
            T_capture_to_infer=diff(inf,cap),T_frame=diff(done,cap))
        for k,t in metrics.items():
            why='invalid_frame' if fail else 'missing_field' if t is None else ''
            buckets[g+(k,)].append((None if why else t,why,val(r,'timeout')==1))
        frame_rows.append(dict(segment=segment,phase=phase,session=key[0],boot=key[1],frame_id=frame,
                               valid_timing=not fail,**metrics))
        if fail or cap is None:close();continue
        hit=val(r,'roi_hit');present=val(r,'presence')
        if not ep and hit==1:
            ep=dict(key=g,start=cap,end=cap,miss=0,has_T_roi_confirm=pub is not None,
                    has_T_A_response=done is not None and ('rule_a_state' in r or r.get('a') is not None),
                    has_T_B_response=done is not None and ('rule_b_state' in r or r.get('b') is not None))
        if ep:
            ep['end']=done or pub or cap
            ep['miss']=0 if hit else ep['miss']+1
            if present==2:
                if pub is not None:ep.setdefault('T_roi_confirm',pub-ep['start'])
                for k in 'ab':
                    if done is not None and (r.get('rule_'+k+'_state')=='EATING' or val(r,k)==2):
                        ep.setdefault('T_'+k.upper()+'_response',done-ep['start'])
            elif 'T_roi_confirm' in ep or ep['miss']>=5:close()
    close()
    result=[]
    for seg,phase in sorted({g[:2] for g in buckets}):
        for name in 'T_cat T_dog T_model T_capture_to_infer T_fusion T_frame T_roi_confirm T_A_response T_B_response'.split():
            obs=buckets[seg,phase,name]
            a=[t for t,_,_ in obs if t is not None]
            missing=collections.Counter(w for _,w,_ in obs if w)
            result.append(dict(input_kind=kind,segment=seg,phase=phase,metric_ms=name,N=len(a),
                mean=statistics.mean(a) if a else None,median=statistics.median(a) if a else None,
                **{'P'+str(i):v.percentile(a,i/100) if a else None for i in (90,95,99)},
                minimum=min(a,default=None),maximum=max(a,default=None),over5000=sum(t>5000 for t in a),
                invalid=len(obs)-len(a),timeouts=sum(bool(t) for _,_,t in obs),
                missing_reasons=json.dumps(missing) if obs else 'no_observed_start_or_missing_fields'))
    if not frame_rows:raise ValueError('no identified frame')
    out.mkdir(exist_ok=False)
    v.write(out/'latency_summary.csv',result);v.write(out/'latency_samples.csv',frame_rows)
    (out/'quality.json').write_text(json.dumps(dict(input_rows=len(rows),kept=len(frame_rows),**counts),indent=2))
    return result
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('input',type=Path);a.add_argument('output',type=Path)
    a.add_argument('--mapping',type=Path);x=a.parse_args();analyze(x.input,x.output,x.mapping)
