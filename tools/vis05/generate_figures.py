"""Offline report generator. Input is the project root or a VIS04 W1 analysis directory."""
import argparse,csv,json,math,warnings
from pathlib import Path
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from PIL import Image
from collections import Counter
import xml.etree.ElementTree as ET

warnings.filterwarnings('error',message='Glyph .* missing.*')
mpl.rcParams.update({'svg.fonttype':'none','font.family':'Noto Sans CJK JP','font.size':14,'axes.spines.top':False,
 'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#acbdc6','text.color':'#18364c',
 'axes.labelcolor':'#18364c','xtick.color':'#435e72','ytick.color':'#435e72','axes.unicode_minus':False})
font_manager.findfont('Noto Sans CJK JP',fallback_to_default=False)
blue,green,red,grey='#225e9a','#00857b','#c55135','#64798a'
def rows(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def num(x):
    try:return float(x)
    except (ValueError,TypeError):return np.nan
def begin(n,title,source,count):
    global fig,key,subtitle
    key=f'B-F{n:02d}'+suffix;subtitle=source+f'   /   N = {count:,}'
    fig=plt.figure(figsize=(16,9),facecolor='white')
    fig.text(.06,.92,key[:5],color=green,fontsize=18,weight='bold')
    fig.text(.165,.91,title,fontsize=26,weight='bold')
    fig.text(.06,.853,subtitle,fontsize=15,color=grey)
def ax(x=.12,y=.19,w=.81,h=.57):
    a=fig.add_axes([x,y,w,h],facecolor='none')
    a.grid(axis='y',color='#dce6eb');a.set_axisbelow(True)
    a.tick_params(length=0,pad=8)
    return a
def save(data,caption,limits):
    fig.text(.06,.053,caption,color=grey,fontsize=14)
    for a in fig.axes:
        for axis,lim in [(a.xaxis,a.get_xlim()),(a.yaxis,a.get_ylim())]:
            axis.set_ticks([x for x in axis.get_majorticklocs() if min(lim)<=x<=max(lim)])
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    for a in fig.axes:
        for ticks in (a.get_xticklabels(),a.get_yticklabels()):
            boxes=[t.get_window_extent(renderer) for t in ticks if t.get_text() and t.get_visible()]
            assert not any(b.overlaps(c) for i,b in enumerate(boxes) for c in boxes[i+1:]),key
    for t in fig.findobj(mpl.text.Text):
        if t.get_visible() and t.get_text():
            b=t.get_window_extent(renderer)
            assert b.x0>=-1 and b.y0>=-1 and b.x1<=1601 and b.y1<=901,(key,t.get_text(),b)
    for ext in ['png','svg']:fig.savefig(out/(key+'.'+ext),dpi=160)
    im=Image.open(out/(key+'.png'))
    assert im.size==(2560,1440) and np.asarray(im.convert('L')).std()>8
    ET.parse(out/(key+'.svg'))
    with (out/(key+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
    index.append(f'## {key} {fig.texts[1].get_text()}\n\n{subtitle}。{caption}。{limits}。路径：figures/{out.name}/{key}.png、.svg、.csv\n')
    plt.close(fig)
def hist(data,source,span):
    begin(1,'模型推理耗时分布',source,len(data))
    keys=list(data[0])[1:]
    for i,k in enumerate(keys):
        xs=np.array([r[k] for r in data])
        a=ax(.086+i*.307,.21,.252 if len(keys)>1 else .79,.42)
        a.hist(xs,bins=24,color=[blue,green,red][i],rwidth=.92)
        a.set_xlabel('推理耗时（ms）')
        if i==0:a.set_ylabel('帧数')
        a.locator_params(axis='x',nbins=3)
        a.ticklabel_format(axis='x',useOffset=False)
        a.text(0,1.31,k,transform=a.transAxes,fontsize=20,weight='bold')
        a.text(0,1.11,f'均值 {xs.mean():.3f}   P95 {np.percentile(xs,95):.3f}\n最大 {xs.max():.3f} ms',transform=a.transAxes,fontsize=14)
    save(data,'双模型为逐帧推理时间之和，不包含采集、状态确认与行为判断',span+'，不能证明完整行为响应达标')
def stateplot(n,data,source,clock):
    if not data:return
    multi=n==4
    begin(n,'区域与余粮条件下的两条规则' if multi else '喂食区域状态随时间变化',source,len(data))
    x=np.array([r['t_s'] for r in data])
    keys=['presence','g','A','B'] if multi else ['presence']
    for j,k in enumerate(keys):
        a=ax(.185,.17+(.154*(3-j) if multi else 0),.745,.122 if multi else .55)
        if k=='g':
            a.plot(x,[r[k] for r in data],color=blue,lw=2)
            a.axhline(5,c=red,ls='--')
            a.set_ylabel('余粮（g）')
        else:
            names=['UNKNOWN','ABSENT','PRESENT'] if not j else ['UNKNOWN','NOT_EATING','EATING']
            y=[names.index(r[k]) for r in data]
            a.step(x,y,where='post',lw=2.7,color=[green,grey,blue,red][j])
            a.set_yticks([0,1,2],names,fontsize=11 if multi else 14);a.set_ylim(-.24,2.24)
            a.set_ylabel(['区域','','规则 A','规则 B'][j])
        if j<len(keys)-1:a.tick_params(labelbottom=False)
        else:a.set_xlabel(clock+'（s）')
    save(data,'虚线为 5 g 参考线，规则差异不能用作进食真值' if multi else '状态表示进入喂食区域的确认结果，不能推断真实进食',
         f'{clock} {x[0]:.3f} 至 {x[-1]:.3f} 秒，按记录顺序显示')
def weights(data,source):
    if not data:return
    begin(3,'猫碗净重与称重状态',source,len(data))
    a=ax(.11,.235,.81,.52)
    x=[r['t_s'] for r in data];y=[r['g'] for r in data]
    a.plot(x,[z if r['valid'] else np.nan for z,r in zip(y,data)],color=blue,lw=1.8)
    for ok,stable,color,label in [(True,True,green,'有效且稳定'),(True,False,red,'有效但不稳'),(False,False,grey,'无效')]:
        sel=[i for i,r in enumerate(data) if r['valid']==ok and (not ok or r['stable']==stable)]
        a.scatter([x[i] for i in sel],[y[i] if ok else a.get_ylim()[0] for i in sel],s=20,c=color,label=f'{label} {len(sel)}',zorder=4)
    a.axhline(5,c=red,ls='--',label='5 g 参考线')
    a.legend(ncol=4,frameon=False,loc='upper left',bbox_to_anchor=(0,1.15))
    a.set_ylabel('净重（g）');a.set_xlabel('设备采样时间（s）')
    save(data,'状态来自已记录的碗秤样本，无效标记仅表示时刻，不代表零克',f'设备秒 {x[0]:.3f} 至 {x[-1]:.3f}，不能证明空碗偏差或行为准确率')
def diagnostics(data,source):
    if not data:return
    begin(5,'未知状态占比与原因',source,len(data))
    cats=['视觉异常','称重失效','过期','不同步','未标定','净重未确认','负重或越界','不稳定','观察窗不足','其他']
    groups=['Vision VISION','Raw Weight BOWL','VisionStale WeightStale VISION_TIME BOWL_TIME','Skew SKEW Time Sequence',
            'Calibration CAL','Tare NO_INSTALLATION_EVIDENCE','Range RANGE','Unstable UNSTABLE','Window']
    a=ax(.18,.18,.74,.55)
    for j,k in enumerate('AB'):
        counts=Counter(next((i for i,l in enumerate(groups) if r[k+'why'] in l.split()),len(cats)-1)
                       for r in data if r[k]=='UNKNOWN')
        a.barh(np.arange(len(cats))+.18*(2*j-1),[counts[i] for i in range(len(cats))],height=.34,color=[blue,green][j],
               label=f'规则 {k} 未知  {sum(counts.values())} / {len(data)}  ({sum(counts.values())/len(data):.1%})')
    a.set_yticks(range(len(cats)),cats);a.invert_yaxis();a.set_xlabel('报告条数')
    a.legend(frameon=False,ncol=2,loc='lower left',bbox_to_anchor=(0,1.01))
    span=f"设备秒 {data[0]['t_s']:.3f} 至 {data[-1]['t_s']:.3f}"
    save(data,'按每条规则的首个拒绝原因计数，窗口不足单独统计',span+'，仅解释软件失效来源')
    begin(6,'行为状态切换分解',source,len(data))
    a=ax(.14,.21,.78,.51);stats=[]
    for j,k in enumerate('AB'):
        c=[0,0,0]
        for p,r in zip(data,data[1:]):
            if ('frame' in r and r['frame']!=p['frame']+1) or r['group']!=p['group'] or not 0<r['t_s']-p['t_s']<2 or p[k]==r[k]:continue
            c[1 if r[k]=='UNKNOWN' else 2 if p[k]=='UNKNOWN' else 0]+=1
        bars=a.bar(np.arange(3)+.18*(2*j-1),c,.34,label='规则 '+k,color=[blue,green][j])
        a.bar_label(bars,padding=4)
        stats.append(dict(rule=k,valid_switch=c[0],enter_unknown=c[1],exit_unknown=c[2]))
    a.set_xticks(range(3),['有效状态之间','进入 UNKNOWN','退出 UNKNOWN'])
    a.set_ylabel('切换次数');a.margins(y=.18);a.legend(frameon=False,ncol=2,loc='lower left',bbox_to_anchor=(0,1))
    save(stats,'仅统计同一连续片段内的相邻记录，间隔达到 2 秒或时间回退时断开',span+'，切换次数不代表真实进食次数')
def skew(data,source):
    if not data:return
    begin(7,'视觉与猫碗采样时间偏差',source,len(data))
    x=np.array([r['signed_ms'] for r in data]);y=np.abs(x)
    a=ax(.12,.2,.8,.43)
    a.plot([r['t_s'] for r in data],x,c=blue,label='视觉采集 − 碗采样')
    a.axhline(750,c=red,ls='--');a.axhline(-750,c=red,ls='--')
    a.set_ylabel('有符号偏差（ms）');a.set_xlabel('设备报告时间（s）')
    for j,(k,t) in enumerate([('有符号',x),('绝对值',y)]):
        fig.text(.12,.755-.052*j,f'{k}   中位数 {np.median(t):.1f}    P95 {np.percentile(t,95):.1f}    最大 {t.max():.1f} ms')
    save(data,f'绝对偏差超过 750 ms 共 {sum(y>750)} 条，占 {np.mean(y>750):.2%}',f"设备秒 {data[0]['t_s']:.2f} 至 {data[-1]['t_s']:.2f}，只反映报告对齐质量")

def area(data,zoom):
    global suffix
    suffix='-zoom' if zoom else ''
    r=[x for x in data if 248<=x['frame']<=281] if zoom else data
    begin(2,'原始命中与区域确认'+('  ·  事件放大' if zoom else '  ·  完整回放'),'历史检测回放   /   S03 猫狗双模型   /   S04–S05 区域规则',len(r))
    x=[z['t_s'] for z in r]
    for j in (0,1):
        a=ax(.16,.54-.32*j,.77,.19)
        a.step(x,[z['raw'] if j==0 else ['UNKNOWN','ABSENT','PRESENT'].index(z['state']) for z in r],
               where='post',lw=2.2,color=[green,blue][j],marker='o' if zoom else None,ms=5)
        a.set_yticks([0,1] if not j else [0,1,2],['未命中','原始命中'] if not j else ['UNKNOWN','ABSENT','PRESENT'])
        a.set_ylim(-.2,1.2+j);a.set_xlim(min(x),max(x))
        for i in [259,273]:a.axvline(data[i-137]['t_s'],color=red,ls='--',alpha=.8)
        if j:a.set_xlabel('主机接收相对时间（s）')
        elif zoom:
            for i,k in [(259,'进入'),(273,'退出')]:
                a.text(data[i-137]['t_s'],1.35,f'第 {i} 帧{k}',ha='center',color=red)
        else:a.text(.12,1.25,'第 259 帧进入  /  第 273 帧退出',transform=a.transAxes,color=red)
    save(r,'虚线为五帧规则的确认时刻，横轴为主机接收时间',f"帧 {r[0]['frame']}–{r[-1]['frame']}，不代表真实动作起点")
    suffix=''

def reference(p):
    data=rows(p)
    assert len(data)==10 and all(int(x['images'])==184 and int(x['GT'])==202 for x in data)
    begin(9,'猫目标检测参考权重对比','历史离线评估   /   VIS01   /   COCO 猫验证子集，184 张正图、202 个标注框   /   权重数',10)
    a=ax(.285,.21,.61,.55)
    ys=np.arange(10)
    for k,c,d in [('AP50',blue,.13),('AP50_95',green,-.13)]:
        xs=[float(r[k])*100 for r in data]
        a.scatter(xs,ys+d,color=c,s=62,label=k.replace('_','–'))
        for x,y in zip(xs,ys+d):a.text(x+.7,y,f'{x:.2f}',va='center',fontsize=11)
    a.set_yticks(ys,[r['model'].replace('espdet_pico_','ESPDet-Pico ').replace('_cat','').replace('_',' × ' if 'pico' in r['model'] else ' ')+f"   ({r['cut']})" for r in data],fontsize=12)
    a.set_xlim(50,100);a.set_xlabel('平均精度（%）');a.legend(loc='lower right',bbox_to_anchor=(1,1),ncol=2,frameon=False)
    save(data,'括号内为固定工作点阈值。AP 来自参考权重的框检测评估，不是行为准确率','VIS01 detection_metrics.csv，CPU 参考 PT，不能外推部署 INT8 精度')
def memory(p):
    data=[]
    for run,name in [('before','原 SENSE'),('detail','VIS03 实验详细版'),('after','VIS04 正式独立版')]:
        sizes={r.split()[0]:int(r.split()[1]) for r in (p/(run+'.sections')).read_text().splitlines() if r.startswith('.dram0.')}
        data.append(dict(profile=name,app=int((p/(run+'.bytes')).read_text()),data=sizes['.dram0.data'],bss=sizes['.dram0.bss']))
    assert [(r['app'],r['data'],r['bss']) for r in data]==[(2955632,24724,31992),(2962672,26276,32104),(2958704,25156,32008)]
    for r in data:r.update(app_delta=r['app']-2955632,dram_delta=r['data']+r['bss']-56716)
    begin(10,'融合模块资源增量','实际构建   /   ESP32-S3   /   ESP-IDF 5.5.4   /   原 SENSE 作为共同基线   /   配置数',3)
    for i,(k,name) in enumerate([('app_delta','应用镜像增量（B）'),('dram_delta','静态 DRAM 增量（B）')]):
        a=ax(.105+.46*i,.21,.345,.5)
        bars=a.bar([0,1],[d[k] for d in data[1:]],width=.54,color=[blue,green])
        a.set_xticks([0,1],[r['profile'] for r in data[1:]]);a.set_title(name,pad=18)
        a.bar_label(bars,fmt='+%d',padding=5);a.margins(y=.2)
    save(data,'独立版较实验版减少应用镜像 3,968 B、静态 DRAM 1,216 B','VIS04 54ec0e2，构建差值不能证明整机联网堆余量')
def historical(root):
    global out,suffix
    b=root/'handoff/20261229/B/VIS01-20261229T132744Z'
    a=root/'handoff/20261230/B'
    out=base/'real'
    models={}
    for r in rows(b/'latency_samples.csv'):
        if r['run']=='S03' and r['metric'] in ('cat_ms','dog_ms','sum'):
            models.setdefault(int(r['index']),{})[r['metric']]=float(r['ms'])
    assert len(models)==1000
    data=[dict(frame=i,CatDetect=r['cat_ms'],DogDetect=r['dog_ms'],双模型=r['sum']) for i,r in models.items()]
    assert all(abs(r['CatDetect']+r['DogDetect']-r['双模型'])<1e-5 for r in data)
    hist(data,'历史实板计时   /   S03   /   ESP32-S3 猫狗检测，逐帧计时','VIS01 latency_samples.csv，帧 137–1136')
    out=base/'historical_replay'
    data=[dict(frame=int(r['frame']),t_s=float(r['elapsed_ms'])/1000,raw=int(r['raw']=='True'),state=r['state']) for r in rows(b/'replay.csv')]
    assert [v['frame'] for u,v in zip(data,data[1:]) if u['state']!=v['state']]==[259,273]
    area(data,False);area(data,True)
    out=base/'real'
    for run,title in [('215939','R3-DRY 215939，Rev12'),('225210','H04-F 225210，历史多修订')]:
        suffix='-'+run
        d=rows(root/f'handoff/20261229/D/D01_20261229_213832/data/real/{run}_pairs.csv')
        data=[dict(t_s=num(r['b_sample_time_ms'])/1000,g=num(r['b_weight_g']),valid=r['b_valid']=='True',
                   stable=num(r['b_stable'])==1,revision=r['b_calibration_revision']) for r in d if math.isfinite(num(r['b_sample_time_ms']))]
        weights(data,'历史实板称重   /   D01 配对记录   /   '+title)
    suffix=''
    reference(b/'detection_metrics.csv')
    memory(a/'VIS04-20261229T181556Z')
    out=base/'synthetic'
    data=[dict(t_s=float(r['evaluated_ms'])/1000,presence=['UNKNOWN','ABSENT','PRESENT'][int(r['presence'])],
           g=float(r['bowl_weight_g']),A=r['rule_a_state'],B=r['rule_b_state'],Awhy=r['rule_a_reason'],Bwhy=r['rule_b_reason'],group=r['segment'])
           for r in rows(a/'VIS03-20261229T170831Z/synthetic_out/frames.csv')]
    stateplot(4,data,'SYNTHETIC  纯模拟   /   VIS03 规则演示   /   无真实行为标签','模拟设备时间')
    diagnostics(data,'SYNTHETIC  纯模拟   /   VIS03 规则演示')
    out=base/'offline_inference'
    rr=rows(a/'VIS02-20261229T164927Z/replay.csv')
    for run in ('215939','224214','225210'):
        suffix='-'+run
        data=[dict(t_s=float(r['timestamp'])/1000,A=r['rule_a_state'],B=r['rule_b_state'],Awhy=r['reason'],Bwhy=r['reason_b'],group=r['revision']) for r in rr if r['source']=='SYNTHETIC_VISION_REAL_WEIGHT' and r['session_id']==run]
        diagnostics(data,'混合回放   /   VIS02   /   真实秤 '+run+' 与模拟 PRESENT，非真实行为')
    suffix=''
def field(p):
    global out,suffix
    info=json.loads((p/'summary.json').read_text())
    kind=info['evidence']
    out=base/('synthetic' if kind=='SYNTHETIC' else 'offline_inference')
    data=rows(p/'frames.csv')
    for epoch in sorted(set(r['epoch'] for r in data)):
        suffix='-'+epoch
        sub=[r for r in data if r['epoch']==epoch and r['duplicate']=='False']
        source=kind+'   /   D02.1 逐帧报告，设备段 '+epoch
        tm=[dict(frame=r['frame'],双模型=float(r['infer'])) for r in sub if r['infer'] and r['vv']=='1']
        if tm:hist(tm,source,'报告去重后总计时')
        x=[dict(t_s=float(r['ms'])/1000,presence=['UNKNOWN','ABSENT','PRESENT'][int(r['presence'])] if r['vv']=='1' else 'UNKNOWN',
             g=num(r['b']),A=['UNKNOWN','NOT_EATING','EATING'][int(r['a'])],B=['UNKNOWN','NOT_EATING','EATING'][int(r['bstate'])],
             Awhy=r['ar'],Bwhy=r['br'],group=r['phase'],frame=int(r['frame'])) for r in sub]
        stateplot(2,x,source,'设备报告时间')
        weights([dict(t_s=float(r['bms'])/1000,g=num(r['b']),valid=r['bowl_ok']=='True',stable=r['bs']=='1') for r in sub],source)
        if info['installation_asserted']:
            stateplot(4,x,source,'设备报告时间');diagnostics(x,source)
        skew([dict(t_s=float(r['ms'])/1000,signed_ms=-int(r['skew']),absolute_ms=abs(int(r['skew']))) for r in sub if r['vv']=='1' and r['bowl_ok']=='True' and 0<=int(r['capture'])<=int(r['ms'])],source)
def v4plots(p,source):
    from behavior_stats import states,why4
    from itertools import groupby
    global out,suffix
    out=base/('real' if source=='REAL_DEVICE' else 'synthetic')
    for i,(boot,group) in enumerate(groupby(rows(p/'V4.csv'),lambda r:r['boot_id'])):
        suffix=f'-V4-{i+1}'
        label=f'{source}   /   INT01-B 设备记录格式   /   分段 {i+1}'
        x=[];aligned=[];part=0;prev=None
        for r in group:
            t=int(r['behavior_completed_ms'])
            if t<0:prev=None;continue
            seq=int(r['seq'])
            if not prev or seq!=prev+1 or r['source_gap']=='1':part+=1
            prev=seq
            x.append(dict(t_s=t/1000,presence=['UNKNOWN','ABSENT','PRESENT'][int(r['presence'])],
                g=num(r['bowl_weight_g']) if r['bowl_weight_valid']=='1' else np.nan,
                A=states[int(r['a'])],B=states[int(r['b'])],Awhy=why4(r,'ar'),Bwhy=why4(r,'br'),group=part))
            tc,tw=int(r['captured_ms']),int(r['bowl_sample_ms'])
            if r['vision_valid']==r['bowl_weight_valid']=='1' and 0<=tc<=t and 0<=tw<=t:
                aligned.append(dict(t_s=t/1000,signed_ms=tc-tw,absolute_ms=abs(tc-tw)))
        if len(x)>1:
            stateplot(4,x,label,'行为完成时间')
            diagnostics(x,label)
        if len(aligned)>1:skew(aligned,label)

def confusion(path):
    global out,suffix
    out=base/'offline_inference'
    if not (path/'pet_truth.csv').exists():raise ValueError('requires reviewed pet truth')
    truth=rows(path/'pet_truth.csv')
    if not truth or any(x['evidence_type']!='REAL_PET' or not x['annotator'] for x in truth):
        raise ValueError('requires independent labels')
    for k in ('a','b'):
        suffix='-'+k
        data=rows(path/k/'confusion.csv')
        report=json.loads((path/k/'report.json').read_text())
        keys=['EATING','NOT_EATING','UNKNOWN','FAILED','MISSING']
        values=np.array([[int(r[m]) for m in keys] for r in data])
        if not report['eating'] or not report['not_eating'] or values.sum()!=len(truth):raise ValueError('both classes required')
        begin(8,'真实宠物行为混淆矩阵','独立人工复核   /   规则 '+k.upper(),len(truth))
        a=ax(.20,.23,.68,.5)
        a.imshow(values,cmap='Blues',aspect='auto')
        a.set_xticks(range(5),keys);a.set_yticks(range(2),keys[:2])
        for i,j in np.ndindex(values.shape):
            a.text(j,i,str(values[i,j]),ha='center',va='center',color='white' if values[i,j]>.55*values.max() else blue)
        a.set_xlabel('预测');a.set_ylabel('真实标签')
        save(data,f"保守准确率 {report['conservative_accuracy']:.2%}，覆盖率 {report['coverage']:.2%}",'限独立复核样本，不能外推其他场景')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--v4-source',choices=['REAL_DEVICE','SYNTHETIC'])
    args=p.parse_args();base=args.output;index=['# 视觉评估图表索引\n'];suffix=''
    for n in ('real','historical_replay','offline_inference','synthetic','pending'):(base/n).mkdir(parents=True,exist_ok=True)
    if (args.input/'frames.csv').exists():field(args.input)
    elif (args.input/'V4.csv').exists():
        if not args.v4_source:p.error('explicit --v4-source required')
        v4plots(args.input,args.v4_source)
    elif (args.input/'pet_truth.csv').exists():confusion(args.input)
    else:
        from flow import flow
        historical(args.input)
        flow(base/'design')
        index.append('## B-F11 视觉与猫碗称重融合流程\n\n冻结源码图，VIS04 54ec0e2 STANDALONE。见 tools/vis03/device.cpp、runtime.hpp 与 behavior_core/behavior.cpp。双输入经校验进入两条规则，读出前复核新鲜度。无样本量，不证明行为准确率。文件为 figures/design/B-F11.png、.svg、.csv。\n')
    if (args.input/'handoff').exists():
        index.append('## 待补证据\n\nB-F04 至 B-F06 的真实 FIELD 版本和 B-F07 需要可信同步输入。B-F08 需要独立真实宠物两类标签及对应冻结预测。pending 不含占位图。\n')
    (base/'FIGURE_INDEX.md').write_text('\n'.join(index),encoding='utf8')
