"""Frozen 54ec0e2 code-path diagram. The CSV is a node and edge list."""
import csv,warnings
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt,font_manager
from matplotlib.patches import FancyBboxPatch,FancyArrowPatch
def flow(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    warnings.filterwarnings('error',message='Glyph .* missing.*')
    mpl.rcParams.update({'font.family':'Noto Sans CJK JP','svg.fonttype':'none'})
    font_manager.findfont('Noto Sans CJK JP',fallback_to_default=False)
    f=plt.figure(figsize=(16,9),facecolor='white')
    ax=f.add_axes([0,0,1,1]);ax.axis('off');ax.set(xlim=(0,1600),ylim=(900,0))
    blue,teal,ink,orange='#225e9a','#00857b','#18364c','#b94b2a'
    data=[];checks=[]
    def text(x,y,s,size,color=ink,ha='center',bold=False):
        return ax.text(x,y,s,ha=ha,va='center',fontsize=size,color=color,weight='bold' if bold else 'normal')
    text(72,56,'B-F11',18,teal,'left',True)
    text(234,56,'视觉与猫碗称重融合流程',26,ink,'left',True)
    text(1525,55,'VIS04  /  STANDALONE  /  54ec0e2',14,ink,'right')
    def node(code,x,y,w,h,title,desc,col,src,links):
        rect=FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0,rounding_size=13',facecolor=col+'0c',edgecolor=col,lw=1.7)
        ax.add_patch(rect)
        a=text(x+w/2,y+29,title,17,col,bold=True)
        b=text(x+w/2,y+65,desc,13.6)
        checks.extend([(rect,a),(rect,b)])
        data.append(dict(id=code,title=title,detail=desc,source=src,next=links))
    def arrow(*pts,col=ink):
        for a,b in zip(pts[:-2],pts[1:-1]):ax.plot([a[0],b[0]],[a[1],b[1]],lw=1.9,c=col)
        ax.add_patch(FancyArrowPatch(pts[-2],pts[-1],arrowstyle='-|>',mutation_scale=18,color=col,lw=1.8,shrinkA=0,shrinkB=2))
    node('V1',74,109,546,95,'视觉输入  ·  OV3660','320 × 240 JPEG 解码，猫狗双模型串行推理',blue,'vision_task.cpp','V2')
    node('W1',672,109,546,95,'重量输入  ·  HX711','原碗固定安装，复用 Rev12 去皮及比例系数',teal,'weight_channel.cpp','W2')
    node('V2',74,244,546,95,'区域命中与多帧确认','置信度 ≥ 0.6，重叠 ≥ 20%，5 帧至少 3 次命中',blue,'roi.cpp / vision_state.cpp','G')
    node('W2',672,244,546,95,'猫碗净重快照','原始 ADC、标定、有限非负、稳定及采样时刻',teal,'runtime.hpp / system_state.cpp','G')
    node('G',74,391,1144,95,'新视觉帧发布后，检查两路快照是否可用','视觉年龄 < 2000 ms，重量年龄 < 750 ms，采样时差绝对值 ≤ 750 ms，重复帧不更新',ink,'device.cpp / runtime.hpp / behavior.cpp','A B U')
    node('A',74,551,546,100,'Rule A  ·  主推断','PRESENT 且余粮 < 5.0 g，其他有效组合为非进食',blue,'Tracker::update','O')
    node('B',672,551,546,100,'Rule B  ·  辅助观察','持续在场，3.0 ± 0.5 s 内下降 ≥ 2.0 g 才判正',teal,'Tracker::candidate','O U')
    node('U',1260,551,270,100,'UNKNOWN','保留原因，等待可信输入',orange,'Observer / inspect','O')
    node('O',74,731,1456,99,'只读行为快照  ·  behavior_view()','读取时复核新鲜度与称重状态，分别保留 A、B 结果。行为模块不发起投喂请求。',ink,'device.hpp / device.cpp','')
    for x in [347,945]:
        arrow((x,204),(x,244));arrow((x,339),(x,391))
        arrow((x,486),(x,551));arrow((x,651),(x,731))
    arrow((1218,439),(1395,439),(1395,551),col=orange)
    text(1395,408,'输入无效或过期',14,orange)
    arrow((1218,603),(1260,603),col=orange)
    text(1127,688,'窗口不足时仅 B 未知',13.5,orange)
    arrow((1395,651),(1395,731),col=orange)
    text(74,866,'源码流程图   /   条件满足表示规则推断，真实行为准确率仍需独立标注。',13.5,ink,'left')
    f.canvas.draw();rend=f.canvas.get_renderer()
    for a,b in checks:
        box=a.get_window_extent(rend);t=b.get_window_extent(rend)
        assert box.contains(t.x0,t.y0) and box.contains(t.x1,t.y1),b.get_text()
    for ext in ['png','svg']:f.savefig(out/('B-F11.'+ext),dpi=160)
    with (out/'B-F11.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
    plt.close(f)
if __name__=='__main__':
    import sys
    flow(sys.argv[1])
