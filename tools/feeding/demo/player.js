let mode=0,rows=[],t=0,playing=false,last=0,manual=[],report='',key='';
const labels=['历史实测数据回放','模拟闭环，未驱动真实舵机','模拟闭环，未驱动真实舵机','人工转移实验'];
const titles=['01　历史称重','02　模拟闭环','03　异常与仲裁','04　人工转移'];
const names=[{'225210':'H04-F · 2026-12-20 22:52:10','215939':'R3-DRY · 2026-12-23 21:59:39'},
 {normal:'20 g · 粗开与补粮',exact:'一步到量',slight:'轻微欠量',vision:'视觉事件',schedule:'计划请求'},
 {stale:'称重过期',touchB:'猫碗触碰',lost:'粮仓减少，碗未增重',remote:'远程重试',unknown:'停止未知',conflict:'四来源冲突',reset:'中途复位',limit:'动作预算耗尽'},{}];
const phases={Precheck:'预检',Coarse:'粗开',Fine:'精补',Closing:'关闭',Settling:'等待稳定',Finished:'结束',Restart:'重启'};
function change(i){
 mode=i;txt('badge',labels[i]);$('lab').hidden=i!==3;$('files').hidden=i===3;
 [...$('tabs').children].forEach((b,j)=>b.className=i===j?'on':'');
 $('files').replaceChildren(...Object.entries(names[i]).sort(([a],[b])=>a==='225210'?-1:b==='225210'?1:0).map(([k,v])=>new Option(v,k)));
 $('span').value=i===0?'300':'30';$('speed').value=i===0?'1':'0.25';load();
}
function load(){
 key=$('files').value;playing=false;report='';
 if(mode===1||mode===2)$('span').value=key==='limit'?'2':'1';
 rows=mode===3?manual.map(r=>[r.seconds,r.h,r.b]):clips[key];
 t=mode===0&&key==='225210'?65.5:mode===3?rows.at(-1)?.[0]||0:0;
 txt('origin',mode===3?'导入配对 CSV，按首尾各 3 对计算':mode===0?'日志相对秒 · 历史标定版本':'目标 20.00 g　H₀ 100.00 g　B₀ 3.00 g　验收 18–22 g');
 draw();
}
function draw(){
 const sim=mode===1||mode===2,total=rows.at(-1)?.[0]||0;
 const points=rows.filter(p=>p[0]<=t),p=points.at(-1)||[],a=p[3]||{};
 if(t>=total)playing=false;
 txt('play',playing?'暂停':'开始');txt('clock',num(t,2)+' / '+num(total,2)+' s');$('seek').value=total?t/total*1000:0;
 const cards={'粮仓 / g':num(p[1],2),'猫碗 / g':num(p[2],2)};
 if(sim)Object.assign(cards,{'减重 / g':num(a.hopper_loss_g,2),'增重 / g':num(a.bowl_gain_g,2),'误差 / g':num(a.target_error_g,2),'差异 / g':num(a.balance_residual_g,2),'动作次数':a.actions,'控制状态':phases[a.phase]||a.phase});
 $('cards').replaceChildren(...Object.entries(cards).map(([k,v])=>{let d=document.createElement('div');d.textContent=k;let b=document.createElement('b');b.textContent=v;d.append(b);return d}));
 state={points,t,mode:'replay',name:labels[mode]+' '+(names[mode][key]||''),a:{}};
 $('weight').innerHTML=graph('weight',state);
 txt('message',sim?decisions[key]+'\n'+a.source+' · '+a.status+' · '+a.reason+'　停止确认 '+(a.stop_confirmed?'是':'否')+'　终值确认 '+(a.weight_confirmed?'是':'否'):
 mode===3?report||'等待人工实验文件或区间选择':'历史载荷记录 · 空缺表示无有效报告 · 不代表自动喂食');
}
titles.forEach((s,i)=>{const b=document.createElement('button');b.textContent=s;b.onclick=()=>change(i);$('tabs').append(b)});
$('files').onchange=load;$('span').onchange=draw;
$('again').onclick=()=>{t=0;playing=true;last=performance.now();draw()};
$('play').onclick=()=>{if(t>=rows.at(-1)?.[0])t=0;playing=!playing;last=performance.now();draw()};
$('seek').oninput=e=>{playing=false;t=(rows.at(-1)?.[0]||0)*e.target.value/1000;draw()};
$('upload').onchange=async e=>{
 manual=[];load();
 try{let file=e.target.files[0];if(file.size>4000000)throw Error('文件过大');
 manual=parseFile(await file.text());$('start').value=manual[0].seconds;$('end').value=manual.at(-1).seconds;load()}
 catch(err){txt('message',err.message)}
};
$('calc').onclick=()=>{try{report=Object.entries(transfer(manual,+$('start').value,+$('end').value)).map(([k,v])=>k+' '+(typeof v==='number'?num(v,3):v)).join('　')}catch(e){report=e.message}draw()};
$('export').onclick=()=>{let url=URL.createObjectURL(new Blob([graph('weight',state,true)],{type:'image/svg+xml'})),a=document.createElement('a');a.href=url;a.download='D01-'+(key||'manual')+'.svg';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)};
change(0);
setInterval(()=>{if(playing){let now=performance.now();t=Math.min(rows.at(-1)[0],t+(now-last)*+$('speed').value/1000);last=now;draw()}},30);
