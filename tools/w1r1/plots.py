import pandas as pd,numpy as np,matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path
import warnings,shutil,xml.etree.ElementTree as ET
from PIL import Image
warnings.filterwarnings('error',message='Glyph .* missing.*')
mpl.rcParams.update({'font.family':'Noto Sans CJK JP','svg.fonttype':'none','font.size':14,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#a6b7c6','axes.unicode_minus':False,'text.color':'#11324a','axes.labelcolor':'#11324a','xtick.color':'#31526a','ytick.color':'#31526a'})
blue,green,red,grey,yel='#2563a9','#06897c','#cc4b34','#697f91','#e09b21'
root=Path('figures');root.mkdir(exist_ok=True);index=[]
real='W1 真实硬件采集';offline='W1 真实输入离线复算  ·  固定安装假设';mix='W1 真实重量 + 模拟持续在场  /  REAL_WEIGHT_SYNTHETIC_PRESENCE'
def read(s):return pd.read_csv(s+'.csv')
def start(tag,title,sub,n=1,m=1,**kw):
 global f,base,heading
 base='B-F'+tag;heading=title+'  /  '+sub
 f,ax=plt.subplots(n,m,figsize=(16,9),**kw)
 f.subplots_adjust(left=.103,right=.965,top=.79,bottom=.155,hspace=.50,wspace=.35)
 f.text(.057,.91,base,fontsize=16,color=green,weight='bold')
 f.text(.205,.904,title,fontsize=25,weight='bold')
 f.text(.057,.84,sub+'    ·    无独立宠物进食标签',fontsize=14,color=grey)
 for a in np.array(ax).flatten():a.grid(axis='y',color='#e0e8ee');a.set_axisbelow(True)
 return ax
def end(d,note):
 f.text(.057,.045,note,fontsize=14,color=grey)
 for ax in f.axes:
    for axis,lim in [(ax.xaxis,ax.get_xlim()),(ax.yaxis,ax.get_ylim())]:
        axis.set_ticks([q for q in axis.get_majorticklocs() if min(lim)<=q<=max(lim)])
 f.canvas.draw();ren=f.canvas.get_renderer()
 for z in f.findobj(mpl.text.Text):
    if z.get_visible() and z.get_text():
        b=z.get_window_extent(ren)
        assert b.x0>=0 and b.y0>=0 and b.x1<=1601 and b.y1<=902,(base,z.get_text(),b)
 for ext in ['png','svg']:f.savefig(root/(base+'.'+ext),dpi=160)
 plt.close(f)
 assert ET.parse(root/(base+'.svg')).find('.//{http://www.w3.org/2000/svg}text') is not None
 assert Image.open(root/(base+'.png')).size==(2560,1440)
 d.to_csv(root/(base+'.csv'),index=False,encoding='utf-8-sig')
 index.append('## '+base+'  '+heading+'\n\n'+note+'。见 figures/'+base+' 的 PNG、SVG、CSV，共 '+str(len(d))+' 行绘图数据。\n')
def legend(a,n=3):a.legend(frameon=False,ncol=n,loc='lower left',bbox_to_anchor=(0,.995),fontsize=12)
x=read('observations');t=(x.ms-x.ms.iloc[0])/1000;wt=(x.tw-x.ms.iloc[0])/1000
g=read('threshold_timeline');sec=g.relative_ms/1000
a=start('12','临界静置时，余粮示值反复跨过 5 g',real+'  ·  low3  /  26 点均有效且稳定')
a.axhline(5,ls='--',color=grey);a.plot(sec,g.bowl_weight_g,'o-',color=blue,label='猫碗示值')
for mask,c,m,l in [(g.cross,red,'o','显示值穿越 12 次'),(g.threshold_uncertain,yel,'s','5.00 g 舍入不确定 5 点')]:
 a.scatter(sec[mask],g.bowl_weight_g[mask],s=205,marker=m,edgecolors=c,facecolors='none',lw=2,label=l,zorder=4)
a.set(xlabel='距首个称重样本（s）',ylabel='净重（g）',ylim=(4.81,5.16));legend(a)
end(g,'均值 4.997 g，范围 4.85 至 5.12 g。低于阈值 11 点，其余 15 点。穿越按相邻显示值统计')
a=start('03-W1','现场猫碗净重与称重状态',real+'  ·  1,866 份报告，6 份缺少有效碗重')
a.plot(wt,x.b,color=blue,lw=1.2,label='有效示值')
bad=x.bs.eq(0)&x.bowl_ok;a.scatter(wt[bad],x.b[bad],s=11,color=red,label='失稳')
a.axhline(5,ls='--',c=green,label='5 g 参考线');a.set(xlabel='距首份设备报告（s）',ylabel='净重（g）');legend(a)
end(x,'起始空白对应缺样。五次转移、低余粮静置和人工减重按设备原始顺序展示')
a=start('04-W1','区域状态、余粮与两条规则',offline,4,1,sharex=True)
f.subplots_adjust(hspace=.29,left=.15)
for j,(k,l) in enumerate([('presence','区域'),('b','余粮（g）'),('a','规则 A'),('bstate','规则 B')]):
 for seg in [slice(0,6),slice(6,None)]:a[j].step(t[seg],x[k][seg],where='post',color=[green,blue,blue,red][j])
 a[j].set_ylabel(l)
 if j==1:a[j].axhline(5,ls='--',color=grey)
 else:a[j].set_yticks([0,1,2],['未知','离场','在场'] if j==0 else ['未知','非进食','进食'],fontsize=11);a[j].set_ylim(-.25,2.25)
a[-1].set_xlabel('距首份设备报告（s）')
end(x,'全部有效视觉状态均为 ABSENT。两条规则均无进食正例，空白为报告断点')
b=read('behavior_summary');e=b[b.source.eq('ASSUMED_INSTALLED')&b.rule.eq('a')]
a=start('05-W1','两条规则的有效覆盖与未判定原因',offline+'  ·  每条规则分母 1,866')
v=x.ar.value_counts().reindex(['Valid','UNSTABLE','DISPLAY_5_UNCERTAIN','BOWL_TIME'])
a.barh(['有效非进食','重量不稳定','显示精度不确定','缺采样时间'],v,color=[green,blue,yel,red]);a.set(xlim=(0,2040),xlabel='报告数（条）');f.subplots_adjust(left=.18)
for i,n in enumerate(v):a.text(n+18,i,f'{n}  ({n/len(x):.2%})',va='center')
end(v.rename_axis('reason').reset_index(name='count'),'A 与 B 相同。缺少独立安装确认时，严格回放全部为未知')
a=start('06-W1','有效状态切换与失效恢复',offline+'  ·  按相邻连续记录计数')
e=e[e.part!='ALL'].copy();e['stage']=e.part.str.replace(r'\d+$','',regex=True).where(~e.part.str.startswith('low'),e.part)
v=e.groupby('stage',sort=False)[['changes','enterU','exitU']].sum()
for j,(k,c,l) in enumerate(zip(v.columns,[green,red,blue],['有效状态变化','进入未知','退出未知'])):
 a.bar(np.arange(len(v))+.25*(j-1),v[k],.25,color=c,label=l)
a.set_xticks(range(len(v)),v.index);a.set_ylabel('次数');legend(a)
end(v.reset_index(),'每条规则进入和退出未知各 29 次，有效状态之间切换 0 次。不同阶段之间不计切换')
a=start('07-W1','图像采集与碗秤采样偏差',real+'  ·  可关联 1,860 条')
a.plot(t,x.signed,c=blue,label='采集时刻减采样时刻');a.plot(t,x.absolute,c=green,label='绝对偏差')
for l in [750,-750]:a.axhline(l,c=red,ls='--')
a.set(xlabel='距首份设备报告（s）',ylabel='时间偏差（ms）');legend(a)
end(x[['frame','ms','capture','tw','signed','absolute']],'绝对偏差中位数 677 ms，P95 为 693 ms，最大 705 ms。无一超过 750 ms')
s=read('states_independent').query('part=="low3"')
a=start('13a','连续确认减少切换，也延后首个判断',mix,4,1,sharex=True)
f.subplots_adjust(hspace=.22,left=.15)
for i,k in enumerate(['S0','S1-2','S1-3','S1-5']):
 a[i].step(sec,s[k].map({'P':0,'L':1,'H':2}),where='post',lw=2.6,c=[red,blue,green,grey][i])
 a[i].set_yticks([0,1,2],['待确认','低','非低'],fontsize=11);a[i].set_ylabel(k);a[i].set_ylim(-.3,2.3)
a[-1].set_xlabel('距首个称重样本（s）')
end(s,'按显示值独立初始化。严格、连续 2、3、5 点的有效切换依次为 12、3、3、0 次')
c=read('comparison_independent')
d=c.iloc[[0,1,2,3,4,5,6,7,8,9,10,11,12,13,17,21]]
a=start('13','切换次数与确认覆盖率需同时评价',mix,2,1,sharex=True);f.subplots_adjust(hspace=.18,bottom=.225)
u=np.arange(len(d));a[0].bar(u,d.switches,color=blue);a[0].set_ylabel('有效切换次数')
a[1].bar(u,d.coverage*100,color=green);a[1].set_ylabel('已确认（%）')
for i,n in enumerate(d.confirmed):
 if not n:a[0].text(i,.4,'NA',ha='center')
a[1].set_xticks(u,d.id,rotation=28,ha='right',fontsize=11)
end(d,'临界段独立初始化。h 的单位为 0.01 g，时间参数单位为 ms。NA 表示全程未确认')
d=c[c.id.str.startswith('S4')].copy()
a=start('13b','时间确认与滞回组合的取舍',mix,1,3)
for j,(k,l) in enumerate([('switches','临界切换（次）'),('coverage','临界覆盖率（%）'),('enter','减重确认延迟（ms）')]):
 z=d[k].to_numpy(float).reshape(5,4)
 if j==0:z[d.confirmed.to_numpy().reshape(5,4)==0]=np.nan
 if j==1:z*=100
 a[j].grid(False);a[j].imshow(z,cmap='Blues',vmin=0,aspect='auto')
 for r,o in np.ndindex(z.shape):
    val=z[r,o];a[j].text(o,r,'NA' if np.isnan(val) else f'{val:.1f}' if j==1 else str(int(val)),ha='center',va='center',color='white' if val>.62*np.nanmax(z) else '#15374b')
 a[j].set_xticks(range(4),['0.05','0.10','0.15','0.20']);a[j].set_yticks(range(5),[250,500,750,1000,1500]);a[j].set_title(l);a[j].set_xlabel('滞回半宽（g）')
a[0].set_ylabel('持续时间（ms）')
end(c[c.id.str.startswith('S4')],'20 组中仅 3 组在临界段完成过确认。人工减重延迟从最终持续低余粮的首个有效稳定点算起')
d=c[c.id.str.startswith('S2')]
a=start('13c','持续确认的实际时间代价',mix)
for j,(k,l,col) in enumerate([('first','临界段首判',blue),('enter','人工减重进入低余粮',green),('exit','人工加粮退出低余粮',yel)]):
 a.bar(np.arange(5)+.25*(j-1),d[k],.25,color=col,label=l)
a.set_xticks(range(5),[250,500,750,1000,1500]);a.set(xlabel='设定持续时间（ms）',ylabel='观测延迟（ms）');legend(a)
end(d,'按实际采样时刻差计算。加粮取三次跨界试验的中位数，延迟以稳定有效输入为起点')
d=read('decrease');r=(d.bms-d.bms.iloc[0])/1000
a=start('14','人工减重与规则 B 观察窗口','真实人工操作  /  规则 B 对照使用模拟持续在场  ·  45 秒',2,1,sharex=True)
a[0].plot(r,d.b,c=blue,label='实际示值')
for reason,l,col in [('UNSTABLE','失稳',red),('Step','跳变保护',yel),('Window','观察窗不足',grey)]:
 m=d.br==reason;a[0].scatter(r[m],d.b[m],c=col,s=34,label=l)
a[0].set_ylabel('净重（g）');legend(a[0],4)
q=read('rule_b_3s_windows')
a[1].scatter((q.t1-d.bms.iloc[0])/1000,q['drop'],s=16,c='#aabac8',label='全部 2.5 至 3.5 秒端点对')
a[1].scatter(r,d.delta,c=green,s=25,label='冻结 B 有效差分（含段前历史）')
a[1].axhline(2,color=red,ls='--',label='2 g 门槛')
a[1].set(xlabel='距首个减重段称重样本（s）',ylabel='减重量（g）');legend(a[1])
end(d,'原始最大下降 5.11 g，跨越失稳点。冻结缓存最大有效下降 0.34 g，未触发进食推断')
q.to_csv(root/'B-F14-windows.csv',index=False)
a=start('15','模型计时与采集至报告时间分布',real+'  ·  两组各 1,866 帧',1,2)
for i,(k,l) in enumerate([('infer','匹配的双模型调用'),('age','采集至设备报告构造')]):
 v=x[k];a[i].hist(v,bins=36 if not i else np.arange(658.5,706.5),color=[blue,green][i]);a[i].axvline(v.mean(),ls='--',c=red)
 a[i].set(xlabel='耗时（ms）',ylabel='帧数',title=f'{l}   均值 {v.mean():.3f} ms')
end(x[['frame','infer','capture','ms','age']],'横轴分别缩放。设备报告构造时间早于 USB 发送，未测量行为完成时间')
a=start('16','空碗静置的净重示值与漂移',real+'  ·  Rev12  /  120 秒',1,2)
d=x[x.part=='static'];r=(d.tw-d.tw.iloc[0])/1000
a[0].plot(r,d.b,c=blue,lw=1.1);a[0].plot(r,np.polyval(np.polyfit(r,d.b,1),r),c=red)
a[0].set(xlabel='距首个称重样本（s）',ylabel='净重（g）')
a[1].hist(d.b,bins=20,color=green);a[1].set(xlabel='净重（g）',ylabel='样本数')
end(d,'267 个有效稳定点，均值 +0.6613 g，最小 +0.46 g，最大 +0.89 g。单次静置不足以确定长期偏移')
d=read('quality')
a=start('17','视觉与双通道称重数据质量',real+'  ·  全会话')
f.subplots_adjust(left=.22)
a.barh(['视觉有效','碗秤有效','碗秤有效稳定','双路有效','双路有效稳定','双路有效中稳定','料仓有效'],d.ratio*100,color=blue)
for i,z in d.iterrows():a.text(101,i,f'{z["count"]}/{z.N}   {z.ratio:.2%}',va='center',fontsize=12)
a.set(xlabel='比例（%）',xlim=(0,130));a.set_xticks(range(0,101,20))
end(d,'有效性只衡量记录是否满足输入条件，不能证明检测或行为分类准确率')
Path('FIGURE_INDEX.md').write_text('# W1 正式图注与索引\n\nW1 SENSE 与 VIS04 54ec0e2 离线复算。B-F14 的全部端点对见 B-F14-windows.csv。\n\n'+'\n'.join(index))
print(len(index),'charts')
