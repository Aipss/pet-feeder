"""Generate report figures from the audited CSV exports only."""
from pathlib import Path
import csv
import xml.etree.ElementTree as ET
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MaxNLocator

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':12,'axes.spines.top':False,
 'axes.spines.right':False,'axes.edgecolor':'#82909c','text.color':'#142f43',
 'axes.labelcolor':'#142f43','svg.hashsalt':'w1','axes.titleweight':'bold'})
blue,green,red='#225697','#00816d','#c44728'
def read(name):
    with open('data/'+name+'.csv') as f:return list(csv.DictReader(f))
def values(rows,key):
    return np.array([float(x[key]) for x in rows])
def panel(title,tag='REAL  /  W1   +   OFFLINE ANALYSIS',n=1):
    global fig
    fig=plt.figure(figsize=(11,5.8))
    fig.text(.10,.93,tag,fontsize=11,color=green,weight='bold')
    fig.text(.10,.847,title,fontsize=19,weight='bold')
    axes=fig.subplots(n,1)
    fig.subplots_adjust(left=.10,right=.96,top=.76,bottom=.16,hspace=.34)
    for ax in np.atleast_1d(axes):
        ax.set_axisbelow(True)
        ax.grid(axis='y',color='#dae4ea')
    return axes
def finish(i):
    p=Path('figures')/f'D{i:02}.svg'
    fig.savefig(p,metadata={'Date':None},bbox_inches='tight',pad_inches=.23)
    fig.savefig(p.with_suffix(".png"),dpi=140,bbox_inches="tight",pad_inches=.23)
    ET.parse(p)
    plt.close(fig)
def show(g,k,a,c):
    sec=values(g,'ms')/1000
    a.plot(sec-sec[0],values(g,k),color=c,lw=1.6,marker='.' if len(g)<150 else None)
    a.set_ylabel(('Bowl' if k=='b' else 'Hopper')+' (g)')
    a.yaxis.set_major_locator(MaxNLocator(4))
def group(s):return [x for x in allrows if x['segment']==s and x['valid']=='True']
allrows=read('derived/weights')
axes=panel('Static readings retain the signed baseline offset',n=2)
for a,k,c in zip(axes,'hb',[blue,green]):
    g=group('static')
    show(g,k,a,c)
    avg=values(g,k).mean()
    a.axhline(avg,color=red,ls='--',label=f'Mean {avg:+.4f} g')
    a.legend(loc='upper right',fontsize=10)
axes[-1].set_xlabel('Device elapsed time (s)')
finish(1)
g=read('derived/trials')
n=values(g,'trial')
for i,title,key1,key2,l1,l2 in [(2,'Five manual transfers against the nominal 20 g target','loss_g','gain_g','Hopper loss','Bowl gain'),
 (3,'Target deviation and mass balance are distinct quantities','delta20_g','residual_g','Bowl gain minus target','Hopper loss minus bowl gain')]:
    a=panel(title)
    for k,l,c,dx in [(key1,l1,blue,-.14),(key2,l2,green,.14)]:
        a.scatter(n+dx,values(g,k),label=l,s=80,color=c)
    a.axhline(20 if i==2 else 0,ls='--',color=red)
    a.set(xlabel='Manual trial',ylabel='Mass (g)' if i==2 else 'Signed difference (g)',xticks=n)
    a.legend(ncol=2,loc='lower center',bbox_to_anchor=(.5,1),frameon=False)
    finish(i)
a=panel('Five-pair confirmation after the operator finish mark')
a.bar(n,values(g,'stable_confirm_s'),color=green,width=.54)
a.axhline(3,color=red,ls='--',label='Controller timeout reference only')
a.set(ylim=(0,3.65),xlabel='Manual trial',ylabel='Elapsed time (s)',xticks=n)
a.legend(loc='upper right',frameon=False)
finish(4)
a=panel('Low bowl mass: 12 crossings in 26 stable pairs')
show(group('low3'),'b',a,blue)
a.axhline(5,color=red,ls='--')
a.set_xlabel('Device elapsed time (s)')
finish(5)
a=panel('Manual removal: 100 valid readings, including transients')
show(group('decrease'),'b',a,green)
a.set_xlabel('Device elapsed time (s)')
finish(6)
a=panel('All 222 counter increments precede the static trial')
g=read('derived/drops')
a.bar(values(g,'group'),values(g,'drops'),color=blue)
a.set(ylabel='Send counter increase (counts)',xlabel='Contiguous group index in drops.csv',xticks=range(0,31,2))
a.text(4,160,'Group 0: initial idle interval\nGroups 1–29: no increase\nNot a packet loss rate',fontsize=14)
finish(7)
a=panel('ACT06 regression checks by suite','SIMULATION  /  SOFTWARE CHECKS')
rows=[read('simulation/'+x) for x in ['RECOVERY_MATRIX','BUSINESS_SCENARIOS','extra','ledger']]
counts=[sum(list(x.values())[-1]=='PASS' for x in g) for g in rows]
a.barh(['Recovery','Business + ACK','Additional checks','Ledger audit'],counts,color=[blue,blue,green,green])
for i,x in enumerate(counts):a.text(x+.25,i,str(x),va='center')
a.set(xlim=(0,31),xlabel='Expected outcomes verified (checks)')
finish(8)
a=panel('20 g target: effect of paired noise and report timing','SIMULATION  /  FIXED MASS TRAJECTORY   +   W1 NOISE')
g=[x for x in read('simulation/models') if x['target']=='20']
for i,k in enumerate(['mae','p95']):
    a.bar(np.arange(3)+.33*(i-.5),values(g,k),.31,color=[blue,green][i],label=['MAE','Absolute P95'][i])
a.set_xticks(range(3),['M0  Synthetic','M1  W1 pairs at 20 ms','M2  W1 pairs + timing'])
a.set_ylabel('Absolute bowl deviation (g)')
a.legend(frameon=False)
finish(9)
