"""Descriptive statistics only. Never derive behavior labels."""
import argparse,csv,json,collections,statistics,math
from pathlib import Path
from itertools import groupby
import numpy as np
def read(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write(p,items):
    if not items:return
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(items[0]));w.writeheader();w.writerows(items)
states=['UNKNOWN','NOT_EATING','EATING']
def cause(x,g):
    if x in ('Range','RANGE') and g<0:return 'negative'
    sets={'vision':'Vision VISION','vision_stale':'VisionStale VISION_TIME','weight':'Raw Weight BOWL',
          'weight_stale':'WeightStale BOWL_TIME','unstable':'Unstable UNSTABLE','calibration':'Calibration CAL',
          'skew':'Skew SKEW','net':'Tare NO_INSTALLATION_EVIDENCE','window':'Window','time':'Time Sequence'}
    return next((k for k,v in sets.items() if x in v.split()),'other')
def why4(x,k):
    why='Valid Session Time Sequence Vision VisionStale WeightStale Skew Raw Calibration Tare Weight NonFinite Range Unstable Interference Window Step'.split()[int(x[k])]
    if why=='Tare':
        if x['bowl_calibration_rev']!='12':return 'Calibration'
        if x['bowl_weight_valid']=='0':return 'Weight'
        if float(x['bowl_weight_g'])<0:return 'Range'
        if x['bowl_stable']=='0':return 'Unstable'
    return why
def samples(p):
    for x in read(p):
        if 'skipped' in x and 'behavior_completed_ms' in x:
            yield dict(source='V4_DEVICE_LOG',session='file',boot=x['boot_id'],stage='monitor',
                frame=int(x['seq']),ms=int(x['behavior_completed_ms']),g=float(x['bowl_weight_g']),
                sample=int(x['bowl_sample_ms']),stable=x['bowl_stable']=='1',ok=x['bowl_weight_valid']=='1',
                A=states[int(x['a'])],B=states[int(x['b'])],aw=why4(x,'ar'),bw=why4(x,'br'),clear=None)
        elif 'bstate' in x:
            if x['duplicate']=='True':continue
            g=float(x['b'] or 'nan')
            why=x['reason4']
            if why=='BOWL' and (x['bc']=='0' or x['brev']!='12'):why='CAL'
            yield dict(source=x['evidence'],session=x['session_id'] or 'UNVERIFIED',boot=x['epoch'],stage=x['phase'],
                frame=int(x['frame']),ms=int(x['ms']),g=g,stable=x['bs']=='1',ok=x['bowl_ok']=='True',sample=int(x['bms']),
                A=states[int(x['a'])],B=states[int(x['bstate'])],aw=why or x['ar'],bw=why or x['br'],clear=x['clear']=='True')
        elif 'timestamp' in x:
            yield dict(source=x['source'],session=x['session_id'],boot='local',stage=x['revision'],frame=int(x['frame_id']),
               ms=int(x['timestamp']),g=float(x['bowl_g']),sample=int(x['sample']),stable=x['bowl_stable']=='1',ok=x['bowl_valid']=='1',
               A=x['rule_a_state'],B=x['rule_b_state'],aw=x['reason'],bw=x['reason_b'],clear=None)
        else:
            yield dict(source=x.get('evidence') or x.get('source') or 'UNVERIFIED',session=x['session_id'],boot=x['boot_id'],
              stage=x['segment'],frame=int(x['seq']),ms=int(x['evaluated_ms']),g=float(x['bowl_weight_g']),sample=int(x['bowl_sample_ms']),
              stable=x['bowl_stable']=='1',ok=x['bowl_weight_valid']=='1',A=x['rule_a_state'],B=x['rule_b_state'],
              aw=x['rule_a_reason'],bw=x['rule_b_reason'],clear=None)
def measure(p,out):
    out.mkdir(exist_ok=False)
    summary=[];duration=[];trans=[];reasons=[];deltas=[];low=[]
    total=len(read(p))
    for i,(key,items) in enumerate(groupby(samples(p),lambda x:tuple(x[k] for k in ['source','session','boot','stage']))):
        s=list(items);meta=dict(zip(['source','session','boot','stage'],key),part=i)
        pairs=[(a,b) for a,b in zip(s,s[1:]) if 0<b['ms']-a['ms']<2000 and b['frame']==a['frame']+1]
        for k in 'AB':
            cnt=collections.Counter(z[k] for z in s)
            ts=collections.Counter();change=[0]*3;longest=cur=0;last=None
            for a,b in pairs:
                dt=b['ms']-a['ms'];ts[a[k]]+=dt
                if a is not last:cur=0
                cur=cur+dt if a[k]=='UNKNOWN' else 0;longest=max(cur,longest);last=b
                if a[k]!=b[k]:change[1 if b[k]=='UNKNOWN' else 2 if a[k]=='UNKNOWN' else 0]+=1
            elapsed=sum(ts.values())
            row=dict(meta,rule=k)
            summary.append(dict(row,n=len(s),**{x:cnt[x] for x in states},coverage=1-cnt['UNKNOWN']/len(s),
                weighted_coverage=1-ts['UNKNOWN']/elapsed if elapsed else None,observed_ms=elapsed,
                longest_unknown_ms=longest,excluded_intervals=len(s)-1-len(pairs)))
            for x in states:duration.append(dict(row,state=x,n=cnt[x],fraction=cnt[x]/len(s),ms=ts[x],
                                               time_fraction=ts[x]/elapsed if elapsed else None))
            trans.append(dict(row,valid_changes=change[0],enter_unknown=change[1],exit_unknown=change[2]))
            c=collections.Counter((cause(x[k.lower()+'w'],x['g']),x[k.lower()+'w']) for x in s if x[k]=='UNKNOWN')
            for (typ,raw),n in c.items():reasons.append(dict(row,category=typ,reason=raw,n=n))
        if key[-1]=='decrease':
            for seconds in range(1,6):
                window=[];drops=[];prev=None
                for x in s:
                    t=x['sample']
                    if prev is not None and t==prev:continue
                    if prev is not None and not 0<t-prev<=1500:window=[]
                    prev=t
                    if not x['stable'] or not x['ok'] or not 0<=x['g']<=100000:window=[];continue
                    pts=[z for z in window if abs(t-z[0]-seconds*1000)<=500]
                    if pts:drops.append(round(min(pts,key=lambda z:abs(t-z[0]-seconds*1000))[1]-x['g'],5))
                    window.append((t,x['g']));window=[z for z in window if z[0]>=t-5500]
                deltas.append(dict(meta,seconds=seconds,n=len(drops),windows_per_frame=len(drops)/len(s),
                    ge2=sum(d>=2 for d in drops),mean=np.mean(drops) if drops else None,median=np.median(drops) if drops else None,
                    p05=np.percentile(drops,5) if drops else None,p95=np.percentile(drops,95) if drops else None,
                    min=min(drops,default=None),max=max(drops,default=None),clears=sum(bool(r['clear']) for r in s)))
        if key[-1].startswith('low') or key[-1]=='static':
            gg={z['sample']:z['g'] for z in s if z['ok']}
            recovery=[];start=None
            prev=None
            for a,b in pairs:
                if prev is not a:start=None
                prev=b
                if a['A']=='UNKNOWN' and start is None:start=a['ms']
                if b['A']!='UNKNOWN' and start is not None:recovery.append(b['ms']-start);start=None
            low.append(dict(meta,uncertain_ratio=sum(g==5 for g in gg.values())/len(gg) if gg else None,
               near_crossings=sum(a['ok'] and b['ok'] and max(abs(a['g']-5),abs(b['g']-5))<=.5 and
                  (a['g']-5)*(b['g']-5)<0 for a,b in pairs),A_recovery_ms=json.dumps(recovery)))
    for n,d in [('summary',summary),('duration',duration),('transitions',trans),('differences',deltas),('threshold',low)]:
        write(out/f'behavior_{n}.csv',d)
    if reasons:write(out/'unknown_causes.csv',reasons)
    else:(out/'unknown_causes.csv').write_text('source,session,boot,stage,part,rule,category,reason,n\n')
    (out/'behavior_summary.json').write_text(json.dumps(dict(total_reports=total,distinct_observations=sum(x['n'] for x in summary if x['rule']=='A'),summary=summary,transitions=trans,causes=reasons),indent=2))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('input',type=Path);a.add_argument('out',type=Path)
    x=a.parse_args();measure(x.input,x.out)
