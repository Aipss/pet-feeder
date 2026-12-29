from audit_drops import read,audit,save
from pathlib import Path
import hashlib,sys,math,statistics as st
from itertools import pairwise

path=Path(sys.argv[1])
assert hashlib.sha256(path.read_bytes()).hexdigest()=='724478837342e3d92362978102d1cc8dde7e47a434843aa3a3f89801cce287f2'
out=Path(sys.argv[2])
out.mkdir(exist_ok=True,parents=True)
t,table,logs,parts=read(path)
audit(t,parts,out)
checks=[]
def check(k,value,ref,digits=0):
    tol=.5*10**(-digits) if digits else 0
    delta=value-ref
    checks.append(dict(metric=k,report=ref,recomputed=value,difference=round(delta,10),
                       tolerance=tol,result='PASS' if abs(delta)<=tol+1e-10 else 'FAIL'))
def seg(name,flag='stable'):
    return [x for x in t if x['segment']==name and x[flag]]
def med(g,k):
    return st.median(x[k] for x in g)
def drift(v):
    return st.median(v[-5:])-st.median(v[:5])
check('reports',len(t),1866)
check('valid',sum(x['valid'] for x in t),1859)
check('stable',sum(x['stable'] for x in t),1762)
check('static',len(seg('static')),267)
for idx,k in enumerate('hb'):
    v=[x[k] for x in seg('static')]
    check(k+'_mean',st.mean(v),[-3.9013,.6613][idx],4)
    check(k+'_sd',st.stdev(v),[.0747,.0743][idx],4)
    check(k+'_ptp',max(v)-min(v),.430,3)
    check(k+'_drift',drift(v),float(table('statistics')[idx]['drift_g']),3)
events=logs('events')
trials=[]
segments=table('segments')
for n,(start,end) in enumerate(zip([x['sec'] for x in events if x['event']=='START move'],
                                   [x['sec'] for x in events if x['event']=='move MARKED']),1):
    assert start==float(segments[2*n-1]['start']) and end==float(segments[2*n]['start'])
    a=[x for x in t if x['sec']<start][-5:]
    b=[x for x in t if x['sec']>=end and x['segment']=='settle'][:5]
    for g in (a,b):
        assert len(g)==5 and all(x['stable'] for x in g)
        assert all(y['ms']-x['ms']<=1200 for x,y in pairwise(g))
    h0,b0,h1,b1=[med(g,k) for g in (a,b) for k in 'hb']
    loss=h0-h1
    gain=b1-b0
    trial=dict(trial=n,h0=h0,b0=b0,h1=h1,b1=b1,loss_g=loss,gain_g=gain,residual_g=loss-gain,
               delta20_g=gain-20,stable_confirm_s=b[-1]['sec']-end,stable_first_s=b[0]['sec']-end,
               start=a[0]['sec'],finish_mark=end,end=b[-1]['sec'])
    trials.append({k:round(v,6) for k,v in trial.items()})
    for k,v in trial.items():
        if k!='trial':check(f'T{n}_{k}',v,float(table('manual')[n-1][k]),3 if k.endswith('_s') or k in ('start','end','finish_mark') else 2)
assert len(trials)==5
save(out/'trials.csv',trials)
stats=[]
for k in ('loss_g','gain_g','delta20_g','residual_g','stable_confirm_s'):
    v=[x[k] for x in trials]
    stats.append(dict(metric=k,mean=st.mean(v),sd=st.stdev(v),median=st.median(v),minimum=min(v),
        maximum=max(v),mean_abs=st.mean(map(abs,v)),rms=math.sqrt(st.mean(x*x for x in v)),max_abs=max(map(abs,v))))
save(out/'statistics.csv',stats)
for i,k,value,d in [(0,'mean',19.974,3),(1,'mean',19.848,3),(2,'mean_abs',.152,3),(2,'max_abs',.280,3),
                    (3,'mean_abs',.150,3),(3,'max_abs',.290,3),(4,'mean',2.0032,4),(4,'maximum',2.063,3)]:
    check(stats[i]['metric']+'_'+k,stats[i][k],value,d)
low=[x['b'] for x in seg('low3')]
v=[x['b'] for x in seg('decrease','valid')]
check('low3',len(low),26)
check('below',sum(x<5 for x in low),11)
check('ge',sum(x>=5 for x in low),15)
check('cross',sum((x<5)!=(y<5) for x,y in pairwise(low)),12)
check('decrease',len(v),100)
check('first',st.median(v[:5]),11.02,2)
check('last',st.median(v[-5:]),4.52,2)
check('net',-drift(v),6.50,2)
save(out/'checks.csv',checks)
keys='idx sec segment ms hms bms h b valid stable drops'.split()
save(out/'weights.csv',[{k:x[k] for k in keys} for x in t])
with (out/'input.txt').open('w') as f:
    for x in t:
        print(x['segment'],x['ms'],x['hms'],x['bms'],x['h'] if x['h'] is not None else 'NA',
              x['b'] if x['b'] is not None else 'NA',int(x['valid']),int(x['stable']),file=f)
    for x in trials:print('trial',x['loss_g'],x['gain_g'],round(x['stable_confirm_s']*1000),file=f)
print('checks',len(checks),[x for x in checks if x['result']=='FAIL'])
for k in ('ms','hms','bms'):
    dt=[b[k]-a[k] for a,b in pairwise(t) if a['valid'] and b['valid']]
    print(k,min(dt),st.median(dt),max(dt))
print('presence2',sum(x['presence']==2 for x in t))
assert all(x['result']=='PASS' for x in checks)
