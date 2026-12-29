from audit import *
f=pd.read_csv('states_independent.csv')
rows=[]
for ph in ['move1','move2','move3','move4','move5','decrease']:
 g=f[f.part==ph].reset_index(drop=True)
 for j in range(1,len(g)):
    if g.S0[j-1]!='U' or g.S0[j]=='U':continue
    i=j-1
    while i and g.S0[i-1]=='U':i-=1
    end=j+1
    while end<len(g) and g.S0[end]==g.S0[j]:end+=1
    for k in f.columns[6:]:
        a=g.iloc[j:end];hit=a[a[k]==a.S0]
        time=None if hit.empty else int(hit.bms.iloc[0])
        rows.append(dict(phase=ph,candidate=k,invalid_onset=g.bms[i],first_valid=g.bms[j],target=g.S0[j],confirmed_at=time,after_valid_ms=time-g.bms[j] if time else None,after_loss_ms=time-g.bms[i] if time else None))
save(rows,'recovery_events')
b=pd.read_csv('comparison_independent.csv')
b['unmatched']=b.disagree+26-b.confirmed
costs=b[['switches','first','enter','exit','recover','unmatched']].to_numpy()
b['pareto']=[np.isfinite(c).all() and not np.any((costs<=c).all(axis=1)&(costs<c).any(axis=1)) for c in costs]
save(b,'pareto')
print(b[b.pareto].id.tolist())
z=pd.read_csv('E2/frames.csv')
assert z.frame.nunique()==1866 and z.reason4.value_counts().to_dict()=={'UNSTABLE':69,'DISPLAY_5_UNCERTAIN':12,'BOWL_TIME':6}
assert z.brev.eq(12).all() and z.hrev.eq(7).all()
assert not z.fault.any()
raw=[q.split() for q in open('private/raw.bin','rb') if q.strip().startswith(b'@D1 ')]
assert len(raw)==len(z) and all(int(a[13])/1000==b.infer for a,b in zip(raw,z.itertuples()))
print('raw matched',len(raw))
for a in ['E1','E2','E3']:
    b=pd.read_csv(a+'/frames.csv')
    c=b[['report','frame','ms','capture','bms','b','bv','bs','presence','a','bstate','ar','br','clear','delta']].copy()
    c['source']={'E1':'STRICT_REPLAY','E2':'FIELD_OFFLINE_INFERENCE_ASSUMED_INSTALLED','E3':'REAL_WEIGHT_SYNTHETIC_PRESENCE'}[a]
    save(c,a+'_derived')
assert len(pd.read_csv('private/segments.csv'))==17
print('segments',all(s['event_end'] for s in json.load(open('E2/summary.json'))['stages']))
print('versions',pd.__version__,np.__version__)
