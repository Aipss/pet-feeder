from pathlib import Path
import sys,re,hashlib,collections
import numpy as np,pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'demo01'))
from data import Decoder,lines
out=Path('data/real')
for key in ['225210','215939']:
 p=Path(sys.argv[1 if key=='225210' else 2])
 raw=p.read_bytes().splitlines()
 d=Decoder(); kinds=collections.Counter(); rows=[]
 for t,s in lines(p):
    if not d.feed(s,t):continue
    tail=re.split(r'I \(\d+\) ',s)[-1]
    kinds[tail.split()[0]]+=1
    if not tail.startswith('weighing: DATA '):continue
    a=dict(re.findall(r'(\w+)=([^ ]+)',tail))
    rows.append(dict(seconds=t,ms=d.d['ms'],channel=tail.split()[2],**{k:float(a[k]) if k in ['weight_g','filtered_raw'] else int(a[k]) for k in 'raw filtered_raw weight_g raw_valid weight_valid stable calibrated sample_time_ms calibration_revision n mSPS timeout fault error'.split()}))
 print(p.name,hashlib.sha256(p.read_bytes()).hexdigest(),len(raw),'exact repeats',len(raw)-len(set(raw)),'multi',sum(x.count(b'I (')>1 for x in raw),'decoded',sum(kinds.values()),kinds,'bad',d.bad)
 df=pd.DataFrame(rows)
 if df.empty:continue
 df['valid']=df.weight_valid.eq(1)&df.raw_valid.eq(1)&df.calibrated.eq(1)&np.isfinite(df.weight_g)
 df['age_proxy']=df.ms-df.sample_time_ms
 df['dt']=df.groupby('channel').sample_time_ms.diff()
 df['report_dt']=df.groupby('channel').ms.diff()
 df['duplicate']=df.duplicated(['channel','sample_time_ms'])
 df['jump']=df.groupby('channel').weight_g.diff().abs()>5
 df.to_csv(out/(key+'.csv'),index=False)
 for ch,x in df.groupby('channel'):
    print(ch,len(x),'valid',x.valid.sum(),'stable valid',(x.valid&x.stable.eq(1)).sum(),'repeat',x.duplicate.sum(),'rollback',(x.dt<0).sum(),'gap>2s',(x.report_dt>2000).sum(),'jump',x.jump.sum(),'age>=750',(x.age_proxy>=750).sum(),'rev',x.calibration_revision.unique())
    for col in ['dt','report_dt','age_proxy']:print(col,x[col].quantile([0,.05,.5,.95,1]).tolist())
 # Only immediate adjacent hopper -> bowl, no interpolation
 h=df[df.channel=='hopper']; b=df.shift(-1).loc[h.index]
 mask=(b.channel=='bowl')&((b.ms-h.ms).between(0,150))
 z=h[mask].add_prefix('h_').join(b[mask].add_prefix('b_'))
 z['skew']=(z.h_sample_time_ms-z.b_sample_time_ms).abs()
 z['ok']=z.h_valid.astype(bool)&z.b_valid.astype(bool)&(z['skew']<=250)&~z.h_duplicate.astype(bool)&~z.b_duplicate.astype(bool)
 stable=z.ok&z.h_stable.eq(1)&z.b_stable.eq(1)
 z['segment']=(~stable|~stable.shift(fill_value=False)|~z.h_ms.diff().between(1,2000)|z[['h_calibration_revision','b_calibration_revision']].diff().ne(0).any(axis=1)|z[['h_weight_g','b_weight_g']].diff().abs().gt(1).any(axis=1)).cumsum()
 z['stable_pair']=stable
 z.to_csv(out/(key+'_pairs.csv'),index=False)
 print('paired',len(z),'ok',z.ok.sum(),'stable',stable.sum(),'skew',z['skew'].quantile([.5,.95,1]).tolist())
 spans=[]
 for i,g in z[stable].groupby('segment'):
    if len(g)<8:continue
    a=dict(segment=i,n=len(g),start=g.h_seconds.iloc[0],end=g.h_seconds.iloc[-1])
    for k in 'hb':
        x=g[k+'_weight_g'];a.update({k+'mean':x.mean(),k+'sd':x.std(),k+'ptp':x.max()-x.min()})
    spans.append(a)
 if spans:
    table=pd.DataFrame(spans).sort_values('n',ascending=False)
    table.to_csv(out/(key+'_windows.csv'),index=False)
    print(table.head(1).to_string(index=False))
