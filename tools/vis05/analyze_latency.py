"""Monotonic device timing only. Never consume host or UTC arrival columns."""
from pathlib import Path
import sys,json,csv,argparse,collections,math,statistics
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vis03'))
import analysis as v
from int01 import monitor,V4
def val(r,k):
    try:
        n=float(r[k])
        return n if math.isfinite(n) and n>=0 else None
    except (ValueError,KeyError,TypeError):return None
def diff(a,b):return a-b if a is not None and b is not None and a>=b else None
def parse(p,mapping):
    if p.suffix.lower() in ('.bin','.log','.txt'):
        events=monitor(p)
        if events:return events,'INT01-B-V4'
        b,d,_,stats=v.readlog(p)
        if b:return b,'B3'
        return [dict(x,session_id='D1',epoch=x['segment'],frame_id=x['frame'],captured_ms=x['capture'],bowl_sample_ms=x['bms'],roi_hit=x['roi'],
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
        return [dict(r,frame_id=r['frame'],captured_ms=r['capture'],vision_valid=r['vv'],model_ms=r['infer'],bowl_sample_ms=r['bms'],roi_hit=r['roi'],phase=r.get('phase',r.get('segment',''))) for r in rows],'D02.1'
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
    buckets=collections.defaultdict(list);counts=collections.Counter();frame_rows=[];retained=[]
    current=None;prev=None;ep=None;segment=0;seen=set()
    extra='T_A_ready_to_positive T_B_window_accumulation T_B_ready_to_completion T_B_ready_fusion T_B_valid_to_positive'.split()
    window=None;first_valid=None;pending_reset=False;last_sample=None;last_seq=None
    def emit(k,n,x):
        if x is not None:buckets[k+(n,)].append((x,'',False))
    def close():
        nonlocal ep,window,first_valid,pending_reset,last_sample
        window=first_valid=last_sample=None
        pending_reset=False
        if ep:
            for metric in ('T_roi_confirm','T_A_response','T_B_response'):
                t=ep.get(metric)
                if not ep['has_'+metric]:continue
                buckets[ep['key']+(metric,)].append((t,'censored' if t is None else '',t is None and ep['end']-ep['start']>5000))
            ep=None
    for r in rows:
        key=tuple(str(r.get(k) or '') for k in ('session_id','boot_id','epoch','phase'))
        if 'bowl_bits' in r and 'bowl_weight_g' not in r:
            r['bowl_weight_g']=v.fp(int(r['bowl_bits']))
        frame=val(r,'frame_id');cap=val(r,'captured_ms');seq=val(r,'seq')
        counts['malformed']+=int(r.get('malformed_before') or 0)+int(r.get('malformed_tail') or 0)
        if frame is None:counts['missing_id']+=1;continue
        fail=bool(val(r,'failure') or val(r,'vision_valid')==0)
        reset=current!=key or (prev and ((cap is not None and prev[1] is not None and cap<prev[1]) or frame<prev[0]))
        if reset:
            if current==key:counts['rollback']+=1
            close();seen=set();prev=None;last_seq=None;segment+=1;current=key
        if val(r,'source_gap'):close()
        if str(r.get('duplicate')).lower()=='true':counts['duplicates']+=1;continue
        ident=('seq',seq) if seq is not None else ('frame',frame)
        if ident in seen or (prev and frame==prev[0] and not fail and cap==prev[1]):counts['duplicates']+=1;continue
        seen.add(ident);retained.append(r)
        if prev and ((seq is not None and last_seq is not None and seq!=last_seq+1) or frame-prev[0]!=1 or (cap is not None and prev[1] is not None and cap-prev[1]>=2000)):
            counts['gaps']+=1;close()
        prev=(frame,cap);last_seq=seq
        ts=val(r,'inference_started_ms');tf=val(r,'fusion_started_ms');tw=val(r,'bowl_sample_ms')
        if last_sample is not None and tw is not None and tw<last_sample:
            counts['weight_rollback']+=1;close()
        if tw is not None and tw==last_sample:counts['reused_weight']+=1
        if tw is not None:last_sample=tw
        phase='cold' if seq==1 or val(r,'cold')==1 else 'ongoing'
        g=(segment,phase)
        inf=val(r,'inference_completed_ms');done=val(r,'behavior_completed_ms');pub=val(r,'vision_published_ms')
        times=[x for x in (cap,ts,inf,pub,tf,done) if x is not None]
        if times!=sorted(times):fail=True;counts['invalid_clock']+=1
        def ms(k):return val(r,k+'_us')/1000 if val(r,k+'_us') is not None else val(r,k+'_ms')
        cat,dog=ms('cat'),ms('dog')
        model=cat+dog if cat is not None and dog is not None else ms('model')
        visual=diff(inf,cap)
        skew=cap-tw if cap is not None and tw is not None else None
        if tw is not None and done is not None and tw>done:
            counts['future_weight']+=1;skew=None
        metrics=dict(T_cat=cat,T_dog=dog,T_model=model,T_fusion=ms('fusion') if ms('fusion') is not None else diff(done,tf),
            T_visual=visual,T_capture_to_infer=visual,T_frame=diff(done,cap),T_post_inference=diff(done,inf),
            T_nonmodel_processing_and_wait=diff(visual,model),T_before_inference=diff(ts,cap),
            signed_skew_ms=skew,absolute_skew_ms=abs(skew) if skew is not None else None)
        for k,t in metrics.items():
            why='invalid_frame' if fail and k not in ('signed_skew_ms','absolute_skew_ms') else 'missing_field' if t is None else ''
            buckets[g+(k,)].append((None if why else t,why,val(r,'timeout')==1))
        frame_rows.append(dict(segment=segment,phase=phase,session=key[0],boot=key[1],frame_id=frame,
                               valid_timing=not fail,behavior_valid=r.get('behavior_valid',r.get('rule_a_valid')),
                               captured_ms=cap,inference_started_ms=ts,inference_completed_ms=inf,
                               vision_published_ms=pub,fusion_started_ms=tf,behavior_completed_ms=done,bowl_sample_ms=tw,
                               **metrics))
        if fail or cap is None:close();continue
        if tw is not None and done is not None and tw>done:close();continue
        hit=val(r,'roi_hit');present=val(r,'presence')
        if not ep and hit==1:
            ep=dict(key=g,start=cap,end=cap,miss=0,has_T_roi_confirm=pub is not None,
                    has_T_A_response=done is not None and ('rule_a_state' in r or r.get('a') is not None),
                    has_T_B_response=done is not None and ('rule_b_state' in r or r.get('b') is not None))
        if ep:
            ep['end']=done or pub or cap
            ep['miss']=0 if hit else ep['miss']+1
            if present==2:
                ep['present']=True
                if pub is not None:ep.setdefault('first_pub',pub)
                aok=val(r,'behavior_valid')!=0 and val(r,'rule_a_valid')!=0
                bstate=r.get('rule_b_state') or {0:'UNKNOWN',1:'NOT_EATING',2:'EATING'}.get(val(r,'b'))
                reason=r.get('rule_b_reason') or ('Window' if val(r,'br')==16 else None)
                positive=aok and (r.get('rule_a_state')=='EATING' or val(r,'a')==2)
                if (aok and (val(r,'behavior_valid')==1 or val(r,'rule_a_valid')==1 or positive)) and pub is not None and tw is not None and val(r,'bowl_weight_g') is not None and val(r,'bowl_weight_g')<5:
                    ep.setdefault('low_ready',max(ep['first_pub'],tw))
                if positive and 'T_A_response' not in ep and 'low_ready' in ep:
                    emit(ep['key'],'T_A_ready_to_positive',diff(done,ep['low_ready']))
                if bstate=='UNKNOWN' and reason!='Window':
                    if window is not None or first_valid is not None:pending_reset=True
                    window=first_valid=None
                elif bstate=='UNKNOWN' and reason=='Window':
                    if first_valid is not None:pending_reset=True;first_valid=window=None
                    if window is None and tw is not None:
                        window=tw
                        if pending_reset:counts['B_reaccumulations']+=1;pending_reset=False
                elif bstate in ('NOT_EATING','EATING') and done is not None:
                    if first_valid is None:
                        emit(g,'T_B_window_accumulation',diff(tw,window))
                        first_valid=done
                    emit(g,'T_B_ready_fusion',metrics['T_fusion'])
                    if pub is not None and tw is not None:
                        emit(g,'T_B_ready_to_completion',diff(done,max(pub,tw)))
                    if bstate=='EATING' and 'T_B_response' not in ep:
                        emit(g,'T_B_valid_to_positive',diff(done,first_valid))
                if pub is not None:ep.setdefault('T_roi_confirm',pub-ep['start'])
                for k in 'ab':
                    if done is not None and (positive if k=='a' else bstate=='EATING'):
                        ep.setdefault('T_'+k.upper()+'_response',done-ep['start'])
            elif ep.get('present') or ep['miss']>=5:close()
    close()
    result=[]
    for seg,phase in sorted({g[:2] for g in buckets}):
        for name in 'T_cat T_dog T_model T_capture_to_infer T_fusion T_frame T_visual T_post_inference T_nonmodel_processing_and_wait T_before_inference signed_skew_ms absolute_skew_ms T_roi_confirm T_A_response T_B_response'.split()+extra:
            obs=buckets[seg,phase,name]
            a=[t for t,_,_ in obs if t is not None]
            missing=collections.Counter(w for _,w,_ in obs if w)
            result.append(dict(over750=sum(t>750 for t in a) if name=='absolute_skew_ms' else None,
                over750_ratio=sum(t>750 for t in a)/len(a) if name=='absolute_skew_ms' and a else None,input_kind=kind,segment=seg,phase=phase,metric_ms=name,N=len(a),
                mean=statistics.mean(a) if a else None,median=statistics.median(a) if a else None,
                **{'P'+str(i):v.percentile(a,i/100) if a else None for i in (90,95,99)},
                minimum=min(a,default=None),maximum=max(a,default=None),over5000=sum(t>5000 for t in a),
                invalid=len(obs)-len(a),timeouts=sum(bool(t) for _,_,t in obs),
                missing_reasons=json.dumps(missing) if obs else 'no_observed_start_or_missing_fields'))
    if not frame_rows:raise ValueError('no identified frame')
    out.mkdir(exist_ok=False)
    if kind=='INT01-B-V4':v.write(out/'V4.csv',retained,list(V4)+['presence','model_us','source_gap','malformed_before','malformed_tail'])
    v.write(out/'latency_summary.csv',result);v.write(out/'latency_samples.csv',frame_rows)
    (out/'quality.json').write_text(json.dumps(dict(input_rows=len(rows),kept=len(frame_rows),**counts),indent=2))
    return result
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('input',type=Path);a.add_argument('output',type=Path)
    a.add_argument('--mapping',type=Path);x=a.parse_args();analyze(x.input,x.output,x.mapping)
