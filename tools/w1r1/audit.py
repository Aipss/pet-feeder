from pathlib import Path
import pandas as pd,numpy as np,json,itertools,collections,csv
import analyze_w1 as w,analysis as v
def save(df,f):
    if not isinstance(df,pd.DataFrame):df=pd.DataFrame(df)
    df.to_csv(f+'.csv',index=False,encoding='utf-8-sig',float_format='%.8f')
def stats(a):
    a=pd.Series(a).dropna()
    return dict(N=len(a),mean=a.mean(),median=a.median(),sd=a.std(),min=a.min(),max=a.max(),**{'p'+str(k):a.quantile(k/100) for k in [1,5,90,95,99]},over5000=sum(a>5000))
x=pd.read_csv('E2/frames.csv')
y=pd.read_csv('E3/frames.csv')
p=pd.read_csv('private/pairs.csv')
assert (x[['frame','ms','capture','bms','presence','roi','b','infer','bs','valid','stable']].fillna(-999)==p[['frame','ms','capture','bms','presence','roi','b','infer','bs','valid','stable']].fillna(-999)).all().all()
assert (x.presence==1).all() and (x.roi==0).all() and (x.vv==1).all() and (~x.present).all()
names=['UNKNOWN','NOT_EATING','EATING']
tags=x.phase.ne(x.phase.shift()).cumsum()
x['part']=x.phase
for ph in ['idle','move','settle']:
 for i,(_,g) in enumerate(x[x.phase==ph].groupby(tags)):
    x.loc[g.index,'part']=ph+str(i+1)
x['sample_id']=x.report+1
x['tw']=x.bms.where(x.bms>=0)
x['age']=x.ms-x.capture;x['wa']=x.ms-x.tw;x['signed']=x.capture-x.tw;x['absolute']=x.signed.abs()
x['ok']=x.reason4.fillna('').isin(['','DISPLAY_5_UNCERTAIN'])
x['low']=x.b.lt(5)
x['a3']=y.a;x['b3']=y.bstate;x['br3']=y.br;x['drop3']=y.delta
if __name__=='__main__':
 tests=[]
 for vv,pres in itertools.product([0,1],[0,1,2,3,None]):
    raw=next(s for s in open('private/raw.bin','rb') if s.strip().startswith(b'@D1 ')).split()
    raw[8]=str(vv).encode()
    if pres is None:del raw[9]
    else:raw[9]=str(pres).encode()
    _,r,*_=w.normalize({'raw.bin':b' '.join(raw)+b'\n'}, {})
    actual=r[0]['present'] if r else 'REJECT'
    expected='REJECT' if pres not in (0,1,2) else pres==2 if vv and pres else None
    assert actual==expected
    tests.append(dict(vv=vv,presence=pres,expected=str(expected),actual=str(actual),passed=True))
 save(tests,'presence_mapping_tests')
 q=pd.read_csv('E2/image_index.csv')
 print('images',len(q),q.matched.sum(),q.sha256.nunique())
 print('missing timestamps',x.boot_id.isna().sum(),x.inference_completed_ms.isna().sum())
 vals=dict(T_model=x.infer,T_capture_to_report=x.age,T_weight_to_report=x.wa,T_visual_weight_skew=x.signed,absolute=x.absolute,tc_interval=x.capture.diff(),tr_interval=x.ms.diff(),tw_interval=x.tw.diff())
 timing=[]
 for k,a in vals.items():
    timing.append(dict(metric=k,**stats(a),missing=a.isna().sum(),negative=(a<0).sum(),abs_over750=(a.abs()>750).sum()))
 save(timing,'timing')
 print(pd.DataFrame(timing).round(3).to_string(index=False))
 print('boundary',sum(x.wa>=750),sum(x.age>=2000),'bms repeats',sum(x.tw.diff()==0),'h',x.hms.where(x.hms>=0).diff().eq(0).sum())
 save(x[['sample_id','part','frame','ms','capture','tw','infer','age','wa','signed','absolute','gap','drops','presence','roi','b','bs','bowl_ok','valid','stable','a','bstate','ar','br','a3','b3','br3','drop3']],'observations')
 save([dict(metric=k,count=int(a.sum()),N=len(a),ratio=a.mean()) for k,a in dict(vision=x.vv,bowl=x.bowl_ok,bowlstable=x.bowl_ok & x.bs.eq(1),both=x.valid,bothstable=x.stable,stable_valid=x.stable[x.valid],hopper=p.h_ok).items()],'quality')
 d=x.drops.diff().fillna(0)
 ds=[];zero=[]
 for ph,g in x.groupby('part',sort=False):
    ds.append(dict(part=ph,n=len(g),start=g.drops.iloc[0],end=g.drops.iloc[-1],increment=d[g.index].sum(),gap=g.gap.sum(),dt_ms=g.ms.iloc[-1]-g.ms.iloc[0]))
    if ph.startswith('low') or ph=='static':
        a=g.b;assert g.ok.all()
        zero.append(dict(part=ph,**stats(a),seconds=(g.bms.iloc[-1]-g.bms.iloc[0])/1000,stable=g.bs.sum(),negative=(a<0).sum(),near1=(a.abs()<=1).sum(),peak=a.max()-a.min(),drift=a.tail(5).median()-a.head(5).median(),slope_g_min=np.polyfit((g.bms-g.bms.iloc[0])/60000,a,1)[0],below=sum(a<5),equal=sum(a==5),cross=sum(g.low!=g.low.shift())-1,Avalid=(g.a>0).sum()))
 save(ds,'drops_by_segment');save(zero,'zero_low')
 print(pd.DataFrame(zero).round(4).to_string(index=False))
 print('fps',1865e3/(x.capture.iloc[-1]-x.capture.iloc[0]),1859e3/(x.capture.iloc[-1]-x.capture.iloc[6]))
 rec=[]
 for e,source in enumerate(['STRICT_REPLAY','ASSUMED_INSTALLED','REAL_WEIGHT_SYNTHETIC_PRESENCE'],1):
    z=pd.read_csv(f'E{e}/frames.csv')
    for part,g in [('ALL',z),*z.groupby(x.part,sort=False)]:
        for state,why in [('a','ar'),('bstate','br')]:
            a=g[state];b=a.shift(-1);dt=g.ms.shift(-1)-g.ms
            good=(dt>0)&(dt<=1200)&(g.frame.diff().shift(-1)==1)&(x.part.loc[g.index].shift(-1)==x.part.loc[g.index])
            t=dt.where(good,0)
            rec.append(dict(source=source,part=part,rule=state,n=len(g),eating=sum(a==2),not_eating=sum(a==1),unknown=sum(a==0),coverage=(a>0).mean(),weighted=t[a>0].sum()/t.sum() if t.sum() else None,changes=sum(good&(a>0)&(b>0)&(a!=b)),enterU=sum(good&(a>0)&(b==0)),exitU=sum(good&(a==0)&(b>0)),reasons=json.dumps(g.loc[a==0,why].value_counts().to_dict()),**{names[i]+'_ms':t[a==i].sum() for i in range(3)}))
 save(rec,'behavior_summary')
 print(pd.DataFrame(rec).query('part=="ALL"').round(4).to_string(index=False))
