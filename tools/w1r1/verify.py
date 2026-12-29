import pandas as pd,numpy as np,json
from pathlib import Path
def get(n):return pd.read_csv(n+'.csv')
w=get('rule_b_3s_windows')
assert w.frozen_selected.sum()==43 and not w.EATING.any()
print('frozen',w[w.frozen_selected]['drop'].describe(percentiles=[.5,.95]))
print('within 3000',len(w[(w.dt<=3000)&(w['drop']>=2)]))
a=get('threshold_timeline')
assert len(a)==26 and a.bowl_low.sum()==11 and a.cross.sum()==12 and a.stable.all() and a.weight_valid.all()
if Path('private/pairs.csv').exists():
    assert np.allclose(a.bowl_weight_g,get('private/pairs').query("segment=='low3'").b)
else:
    print('Derived only: original FIELD cross-check requires protected input')
    assert np.allclose(a.bowl_weight_g,get('observations').query("part=='low3'").b)
bounds={}
for g in a.bowl_weight_g:
 d={}
 for z in ([0,1] if g==5 else [int(g<5)]):
    d[z]=(min([lo+(k!=z) for k,(lo,hi) in bounds.items()] or [0]),max([hi+(k!=z) for k,(lo,hi) in bounds.items()] or [0]))
 bounds=d
print('bounds',bounds)
c=get('comparison_independent')
assert c.switches[:4].tolist()==[12,3,3,0]
assert (c.confirmed==0).sum()==19
m=get('threshold_candidates')
assert (m.confirmed_samples+m.pending_samples+m.unknown_samples==m.low_samples+m.not_low_samples+m.pending_samples+m.unknown_samples).all()
for tag in ['independent','continuous']:
 s=get('states_'+tag)
 for r in get('comparison_'+tag).itertuples():
    z=s.loc[s.part=='low3',r.id]
    assert z.isin(['L','H']).sum()==r.confirmed
    assert ((z=='L')&(z.shift()=='H')|(z=='H')&(z.shift()=='L')).sum()==r.switches
print(m[(m.scenario.isin(['low1','low2','low4','low5','static']))&(m.initialization_mode=='independent')].groupby('scenario').agg({'coverage':'min','disagree':'sum'}))
x=get('observations')
print('time',x.age.mean(),x.infer.mean(),x.signed.mean(),x.drops.diff().value_counts())
assert np.allclose(x.age,x.ms-x.capture) and abs(x.age.mean()-677.73)<.005
assert (x.frame.diff()==1).sum()==1864 and (x.presence==1).all() and x.roi.sum()==0
for e in [1,2,3]:
 f=get(f'E{e}/frames' if Path(f'E{e}/frames.csv').exists() else f'E{e}_derived')
 for a in ['a','bstate']:
    r=get('behavior_summary').query('part=="ALL" and rule==@a').iloc[e-1]
    assert [(f[a]==i).sum() for i in range(3)]==[r.unknown,r.not_eating,r.eating]
print('PASS')
