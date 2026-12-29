"""Report-level endpoint comparison. Offline only, no interpolation or reweighting."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

methods = dict(E0=1,E1=1,E2=3,E3=5,E4=5,E5=10)
delays = (5,10,20,30,60)

def sampling(z,name):
    for k in ('h','b'):
        dt=z[k+'_sample_time_ms'].diff()
        dn=z[k+'_n'].diff()
        print(name,k,'report ms',z[k+'_ms'].diff().quantile([.5,.95,1]).tolist(),
              'sample ms all',dt.quantile([.5,.95,1]).tolist(),
              'advancing',dt[dt>0].quantile([.5,.95,1]).tolist(),
              'repeats',sum(dt==0),'same n',sum((dt==0)&(dn==0)),
              'sample >2.5s',sum(dt>2500),'counter regression',sum(dn<0),
              'median n increment',dn[dt>0].median(),'median mSPS',z[k+'_mSPS'].median())
    print('valid pairs',z.ok.sum(),'skew ms',z.loc[z.ok,'skew'].quantile([.5,.95,1]).tolist(),
          'valid pair dt ms',z.loc[z.ok,'clock'].diff().quantile([.5,.95,1]).tolist())

def evaluate(folder,key,name):
    z=pd.read_csv(folder/(key+'_pairs.csv'))
    z['clock']=z[['h_sample_time_ms','b_sample_time_ms']].max(axis=1)
    sampling(z,name)
    a=z[z.h_seconds.between(72,995.74)] if key=='225210' else z
    assert len(a)==(822 if key=='225210' else 168)
    assert a.stable_pair.all() and a.ok.all() and a.segment.nunique()==1
    for k in ('h','b'):
        assert a[k+'_calibration_revision'].nunique()==1
        assert a[k+'_sample_time_ms'].diff().iloc[1:].between(1,2500).all()
        assert a[k+'_n'].diff().iloc[1:].gt(0).all()
        assert a[k+'_age_proxy'].sub(a[k+'_age_proxy'].min()).between(0,749).all()
        x=a[k+'_weight_g']
        print(name,k,'mean sd ptp',x.mean(),x.std(),x.max()-x.min(),'rev',a[k+'_calibration_revision'].iloc[0])
    assert a['skew'].max()<=250 and a.index.to_series().diff().iloc[1:].eq(1).all()
    t=a.clock.to_numpy()/1000
    print('duration',t[-1]-t[0],'dt',np.quantile(np.diff(t),[.5,.95,1]))
    # Click aligned with an existing report, then wait for three fresh reports.
    h,b=[a[k+'_weight_g'].to_numpy() for k in ('h','b')]
    waits=[]
    for i in range(len(t)):
        for j in range(i+3,len(t)):
            if t[j-2]-t[i]<=1.5:continue
            if max(np.ptp(h[j-2:j+1]),np.ptp(b[j-2:j+1]))>1:continue
            if min(a[k+'_sample_time_ms'].iloc[j]-a[k+'_sample_time_ms'].iloc[j-2] for k in ('h','b'))<1800:continue
            waits.append(t[j]-t[i])
            break
    print('E2 guarded wait n median p95 max',len(waits),np.quantile(waits,[.5,.95,1]))
    rows=[]
    for delay in delays:
        for i,ti in enumerate(t):
            j=int(np.argmin(abs(t-ti-delay)))
            if abs(t[j]-ti-delay)>.75:continue
            rows.append((i,j,delay))
    base=pd.DataFrame(rows,columns=['i','j','lag_s'])
    chunks=[]
    for method,n in methods.items():
        w=base[(base.i>=n-1)&(base.j-base.i>=n)].copy()
        i,j=w.i.to_numpy(),w.j.to_numpy()
        w['dataset']=name;w['method']=method;w['n']=n
        w['common5']=(i>=4)&(j-i>=5)
        w['common10']=(i>=9)&(j-i>=10)
        for label,ix in [('start',i),('end',j)]:
            w[label+'_first_pair']=a.index.to_numpy()[ix-n+1]+1
            w[label+'_last_pair']=a.index.to_numpy()[ix]+1
            w[label+'_ms']=t[ix]*1000
            w[label+'_span_s']=t[ix]-t[ix-n+1]
        w['actual_s']=t[j]-t[i]
        for k in ('h','b'):
            r=a[k+'_weight_g'].rolling(n)
            x=(r.median() if method=='E4' else r.mean()).to_numpy()
            w[k+'0']=x[i];w[k+'1']=x[j]
        w['apparent_bowl_gain_g']=w.b1-w.b0
        w['apparent_hopper_loss_g']=w.h0-w.h1
        w['balance_residual_g']=w.apparent_hopper_loss_g-w.apparent_bowl_gain_g
        chunks.append(w)
    return pd.concat(chunks,ignore_index=True)

def summarize(w):
    rows=[]
    for name,g in w.groupby('dataset'):
        for lag in [*delays,0]:
            a=g[g.lag_s==lag] if lag else g
            total=sum(a.method=='E1')
            for scope in ['available','common5','common10']:
                s=a if scope=='available' else a[a[scope]]
                for m in methods:
                    if m=='E5' and scope=='common5':continue
                    x=s[s.method==m]
                    spans=np.r_[x.start_span_s,x.end_span_s]
                    for col in ['apparent_bowl_gain_g','apparent_hopper_loss_g','balance_residual_g']:
                        v=x[col].round(8);u=v.abs()
                        row=dict(dataset=name,lag_s=lag,scope=scope,method=m,metric=col,count=len(x),
                                 candidates=total,coverage=len(x)/total)
                        if len(x):
                            row.update(mean=v.mean(),mae=u.mean(),sd=v.std(),p50=u.median(),p95=u.quantile(.95),
                                p99=u.quantile(.99),maximum=u.max(),gt05=(u>.5).mean(),gt1=(u>1).mean(),gt2=(u>2).mean(),
                                span_s=np.median(spans),span95_s=np.quantile(spans,.95),actual_s=x.actual_s.median())
                        rows.append(row)
    return pd.DataFrame(rows)

def plots(w,m,out):
    for k,title in enumerate(['Absolute apparent bowl gain','Window span vs apparent gain','Apparent change by endpoint separation'],1):
        fig,axs=plt.subplots(1,2,figsize=(12,5),layout='constrained')
        fig.suptitle(title+'\nOffline historical measurements | No automatic dispensing')
        for ax,(ds,g) in zip(axs,w[w.common10].groupby('dataset')):
            ax.set_title(ds+' • matched endpoints');ax.grid(alpha=.2)
            q=m[(m.dataset==ds)&(m.scope=='common10')&(m.metric=='apparent_bowl_gain_g')]
            if k==1:
                ax.boxplot([a.apparent_bowl_gain_g.abs() for _,a in g.groupby('method')])
                ax.set_xticks(range(1,7),list(methods));ax.set_xlabel('Method');ax.set_ylabel('Absolute gain (g)')
            if k==2:
                ax.set(xlabel='Median window span (s)',ylabel='P95 absolute gain (g)')
                for r in q[q.lag_s==0].itertuples():
                    ax.scatter(r.span_s,r.p95)
                    ax.annotate(r.method,(r.span_s,r.p95),xytext=(3,5 if r.method not in ('E1','E4') else -12),textcoords='offset points')
                ax.margins(.15)
            if k==3:
                short=m[(m.dataset==ds)&(m.metric=='apparent_bowl_gain_g')&
                        (m.scope=='common5')&m.lag_s.isin([5,10])]
                ax.set_title(ds+' • 5/10 s exclude E5')
                for method,y in pd.concat([short,q[q.lag_s>=20]]).groupby('method'):
                    ax.plot(y.lag_s,y.p95,'o-',label=method)
                ax.legend(ncol=2);ax.set(xlabel='Nominal gap (s), eligible only',ylabel='P95 absolute gain (g)')
        for ext in ['png','svg']:fig.savefig(out/f'D02-R0{k}.{ext}',dpi=160)
        plt.close(fig)

if __name__=='__main__':
    folder,out=map(Path,sys.argv[1:]);(out/'figures').mkdir(parents=True,exist_ok=True)
    w=pd.concat([evaluate(folder,'225210','H04-F'),evaluate(folder,'215939','R3-DRY')])
    m=summarize(w)
    w.to_csv(out/'estimator_windows.csv',index=False,float_format='%.8f')
    m.to_csv(out/'estimator_metrics.csv',index=False,float_format='%.8f')
    plots(w,m,out/'figures')
    print(m[(m.metric=='apparent_bowl_gain_g')&(m.lag_s==0)&(m.scope=='common10')].round(5).to_string(index=False))
