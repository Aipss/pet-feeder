from audit import *
# Same VIS04 prefilter except decimal boundary in the explicit display-value experiment.
r=list(csv.DictReader(open('E3/frames.csv',encoding='utf-8-sig')))
for o,t in zip(r,x.itertuples()):
    for k in 'frame ms bms capture epoch'.split():o[k]=int(o[k])
    o.update(duplicate=False,gap=t.gap,rollback=False,presence=2,b=t.b,reason4='' if t.ok else t.reason4)
w.replay(r,True,Path('tmp/oracle'))
s0=[{0:'U',1:'H',2:'L'}[o['a']] for o in r]
assert all(a==('U' if not t.ok else 'L' if t.b<5 else 'H') for a,t in zip(s0,x.itertuples()))
z=[o.copy() for o in r if o['phase']=='decrease']
w.replay(z,True,Path('tmp/oracle'))
save([{k:o[k] for k in ['frame','bms','b','bstate','br','clear','delta']} for o in z],'rule_b_isolated')
print('isolated',collections.Counter(o['br'] for o in z))
params=[('S0',0,0)]+[('S1',n,0) for n in (2,3,5)]+[('S2',n,0) for n in (250,500,750,1000,1500)]+[('S3',0,h) for h in (5,10,15,20)]+[('S4',n,h) for n in (250,500,750,1000,1500) for h in (5,10,15,20)]+[(k,n,0) for k in ['S5','S6'] for n in (3,5,8)]
src='REAL_WEIGHT_SYNTHETIC_PRESENCE'
def simulate(k,n,h,mode):
    if k=='S0':return s0
    ans=[];prev=None;state='P'
    for t in x.itertuples():
        if not prev or not t.ok or not prev.ok or t.frame!=prev.frame+1 or t.bms<prev.bms or t.bms-prev.bms>1200 or (mode=='independent' and t.part!=prev.part):
            state='P';wait=None;count=0;buf=[]
        elif t.bms==prev.bms:
            ans.append(state);continue
        prev=t
        if not t.ok:ans.append('U');continue
        g=round(t.b*100)
        if k in ['S5','S6']:
            buf=(buf+[g])[-n:]
            if len(buf)==n:state='L' if (sum(buf)<500*n if k=='S5' else np.median(buf)<500) else 'H'
        else:
            side='L' if g<500-h else 'H' if g>=500+h else None
            if side==state or side==None:wait=None;count=0
            else:
                if side!=wait:wait=side;start=t.bms;count=0
                count+=1
                if (count>=n if k=='S1' else t.bms-start>=n):state=side;wait=None;count=0
        ans.append(state)
    return ans
def longest(a,dt,c):
    best=curr=0
    for q,span in zip(a,dt):
        curr=curr+span if q==c else 0;best=max(best,curr)
    return best
def metrics(part,ii,ans):
    a=np.array(ans)[ii];t=times[ii];b=np.array(s0)[ii]
    dt=np.diff(t,append=t[-1]);dt[(dt<0)|(dt>1200)]=0
    ok=np.isin(a,['L','H']);pairs=ok[1:]&ok[:-1]&(dt[:-1]>0)
    recovery=[];delay=None;exit=None
    for j in np.flatnonzero((b[1:]!='U')&(b[:-1]=='U'))+1:
        for l in range(j,len(a)):
            if b[l]=='U':break
            if ok[l]:recovery.append(t[l]-t[j]);break
    if part=='decrease' or part in ['move1','move3','move5']:
        target='L' if part=='decrease' else 'H'
        j=len(b)-1
        while j>0 and b[j-1]==target:j-=1
        done=next((t[l]-t[j] for l in range(j,len(t)) if a[l]==target),None)
        if part=='decrease':delay=done
        else:exit=done
    return dict(scenario=part,input_source=src,candidate_id=cid,parameter_set=f'n_or_ms={n} h={h/100}',initialization_mode=mode,valid_samples=sum(b!='U'),confirmed_samples=ok.sum(),pending_samples=sum(a=='P'),unknown_samples=sum(a=='U'),low_samples=sum(a=='L'),not_low_samples=sum(a=='H'),coverage=ok.mean(),time_weighted_coverage=dt[ok].sum()/dt.sum() if dt.sum() else None,state_transitions=sum(pairs&(a[1:]!=a[:-1])),unknown_entries=sum((a[1:]=='U')&(a[:-1]!='U')),unknown_recoveries=sum((a[1:]!='U')&(a[:-1]=='U')),first_confirmation_ms=t[ok][0]-t[0] if ok.any() else None,enter_low_delay_ms=delay,exit_low_delay_ms=exit,recovery_delay_ms=np.median(recovery) if recovery else None,recovered=len(recovery),longest_pending_ms=longest(a,dt,'P'),longest_unknown_ms=longest(a,dt,'U'),threshold_crossings=sum((b[1:]!=b[:-1])&(b[1:]!='U')&(b[:-1]!='U')&(dt[:-1]>0)),disagree=sum(ok&(a!=b)),notes='display; L<500 centigrams; U invalid; P pending')
times=x.bms.to_numpy()
allm=[];wide=[];groups=list(x.groupby('part',sort=False).indices.items())
for mode in ['independent','continuous']:
    table=x[['sample_id','part','ms','bms','b','ok']].copy()
    for k,n,h in params:
        cid=k+(f'-{n}' if n else '')+(f'-h{h}' if h else '')
        ans=simulate(k,n,h,mode);table[cid]=ans
        for part,ii in groups:allm.append(metrics(part,ii,ans))
    save(table,'states_'+mode)
m=pd.DataFrame(allm)
save(m,'threshold_candidates');save(m[m.candidate_id.str.startswith(('S2','S4'))],'time_confirmation');save(m[m.candidate_id.str.startswith(('S5','S6'))],'stable_window_comparison')
for mode in ['independent','continuous']:
    u=m[m.initialization_mode==mode]
    rows=[]
    for cid,g in u.groupby('candidate_id',sort=False):
        a=g[g.scenario=='low3'].iloc[0]
        b=g[g.scenario=='decrease'].iloc[0]
        c=g[g.scenario.str.startswith('move')]
        rows.append(dict(id=cid,switches=a.state_transitions,first=a.first_confirmation_ms,enter=b.enter_low_delay_ms,exit=c.exit_low_delay_ms.median(),recover=c.recovery_delay_ms.median(),coverage=a.coverage,unknown=a.unknown_samples/26,pending=a.pending_samples/26,longest=a.longest_pending_ms,disagree=a.disagree,confirmed=a.confirmed_samples))
    f=pd.DataFrame(rows);save(f,'comparison_'+mode)
    if mode=='independent':print(f.round(3).to_string(index=False))
g=x[x.phase=='low3']
out=pd.DataFrame(dict(i=np.arange(1,27),sample_id=g.sample_id,timestamp=g.ms,frame_id=g.frame,bowl_sample_ms=g.bms,relative_ms=g.bms-g.bms.iloc[0],bowl_weight_g=g.b,display_precision=.01,stable=g.bs,weight_valid=g.bv,fresh=g.wa<750,sync_valid=g.absolute<=750,bowl_low=g.low,threshold_uncertain=g.b==5,actual_presence=g.presence,frozen_rule_a=g.a,synthetic_present_rule_a=g.a3,reason=g.ar,cross=g.low!=g.low.shift(fill_value=g.low.iloc[0])))
save(out,'threshold_timeline')
a=g.low.to_numpy();t=g.bms.to_numpy();runs=np.diff(np.r_[t[0],t[1:][a[1:]!=a[:-1]],t[-1]])
print('runs',runs,runs.mean(),runs[1:-1].mean())
