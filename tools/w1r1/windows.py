from audit import *
g=y[y.phase=='decrease'].reset_index(drop=True)
allrows=[];nearest=[]
for sec in range(1,6):
 for j,b in g.iterrows():
    pts=[]
    for i in range(j-1,-1,-1):
        a=g.iloc[i];dt=b.bms-a.bms
        if dt>1000*sec+500:break
        if dt<1000*sec-500:continue
        sub=g.iloc[i:j+1]
        pts.append(dict(seconds=sec,start=i+1,end=j+1,frame0=a.frame,frame1=b.frame,t0=a.bms,t1=b.bms,dt=dt,g0=a.b,g1=b.b,drop=round(a.b-b.b,2),endpoints=bool(a.bs and b.bs),continuous=sub.reason4.isna().all(),stable0=a.bs,stable1=b.bs,reason=b.br,selected=False))
    if pts:
        best=min(pts,key=lambda r:abs(r['dt']-1000*sec))
        best['selected']=True
        nearest.append(best)
        allrows+=pts
q=pd.DataFrame(allrows);t=q[q.seconds==3].copy()
w=t
b=pd.read_csv('rule_b_isolated.csv')
# Match closest eligible historical point after each reset and verify against frozen deltas.
w['frozen_selected']=False
for j,t in enumerate(b.itertuples(),1):
 if t.br!='Valid':continue
 pts=w[(w.end==j)&w.continuous&(w.start>b.index[b.clear & (b.index<j)].max()+1 if b.clear.iloc[:j].any() else w.start>0)]
 idx=(pts.dt-3000).abs().idxmin()
 assert abs(w.loc[idx,'drop']-t.delta)<1e-5
 w.loc[idx,'frozen_selected']=True
assert w.frozen_selected.sum()==43
w['EATING']=w.frozen_selected&(w['drop']>=2)
t=w
save(t,'rule_b_3s_windows');save(q,'all_differences')
h=g[g.br=='Valid']
print('n',len(h),'range',h.delta.min(),h.delta.max(), 'clears',g.clear.sum())
print(g[g.br=='Step'][['b','bms','frame']])
print(t.groupby(['endpoints','continuous','selected']).size())
for title,r in [('raw',t),('stableEnds',t[t.endpoints]),('continuous',t[t.continuous]),('selected',t[t.frozen_selected])]:
    print(title,len(r),sum(r['drop']>=2),r.loc[r['drop'].idxmax()].to_dict())
print('delta',g.b.diff().min(),g.bms.diff().describe().to_dict())
summ=[]
for sec,r in q.groupby('seconds'):
 for title,z in [('raw',r),('ends',r[r.endpoints]),('continuous',r[r.continuous]),('closest',r[r.selected]),('closest_valid',r[r.selected&r.continuous])]:
    e=0;last=-1
    for a in z[z['drop']>=2].sort_values('t0').itertuples():
        if a.t0>last:e+=1
        last=max(last,a.t1)
    summ.append(dict(seconds=sec,mode=title,**stats(z['drop']),events=e,**{f'ge{k}':(z['drop']>=k).sum() for k in [.5,1,1.5,2]}))
save(summ,'window_stats')
print(pd.DataFrame(summ).query('seconds==3').round(3).to_string(index=False))
print('delta',stats(h.delta))
print(g.iloc[[0,1,2,3,4,-5,-4,-3,-2,-1]][['b','bms']])
print(g[g.br=='Valid'].index.tolist())
save(g[['frame','bms','b','bs','bowl_ok','br','delta','clear','bstate']],'decrease')
