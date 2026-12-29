'use strict';
const $=id=>document.getElementById(id),txt=(i,t)=>$(i).textContent=t;
const num=(v,n=1)=>Number.isFinite(v)?v.toFixed(n):'--';
const duration=s=>Number.isFinite(s)?[Math.floor(s/3600),Math.floor(s/60)%60,Math.floor(s)%60].map(v=>String(v).padStart(2,'0')).join(':'):'--';
const esc=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const fmt=(v,u,n)=>num(v,n)+'<i>'+u+'</i>';
const colors=['#008b79','#dc792c'];
let state,freeze=false,drag=false,toastTimer,lastImg='',busy=false;
function msg(s){txt('panelMsg',s);if($('panel').open)return;txt('toast',s);$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,4200)}
async function files(){
 const list=await (await fetch('/files')).json(), old=$('files').value;
 $('files').replaceChildren(...list.sort().map(k=>{
 const keys={'215939':'R3-DRY · 正常通信','220433':'R3-DRY · 故障注入','211530':'R3 · 状态查询','211553':'R3 · 首读异常','224214':'H04-F · 标定过程','225210':'H04-F · 载荷变化'};
 const name=Object.keys(keys).find(x=>k.includes('-'+x+'-'));
 return new Option(name?keys[name]:k,k)}))
 $('files').value=list.includes(old)?old:list.find(x=>x.includes('215939'))||list[0]||''
}
async function control(op,data={}){
 freeze=false;
 try{let r=await fetch('/control',{method:'POST',headers:{'Content-Type':'application/json','X-Pet':'1'},body:JSON.stringify({op,...data})});
 let j=await r.json();txt('panelMsg','');if(j.message)msg(j.message);
 if(['record','close'].includes(op))await files();
 if(['replay','connect','close','seek'].includes(op))lastImg='';
 await refresh()}catch(e){msg('本地服务无响应，请检查终端')}
}
$('connect').onclick=()=>control(state?.mode==='live'?'close':'connect',{port:$('port').value.trim().toUpperCase()});
$('replay').onclick=()=>control('replay',{file:$('files').value});
$('pause').onclick=()=>{if(state.mode==='replay')control('play');else{freeze=!freeze;txt('pause',freeze?'恢复':'暂停');txt('mode',freeze?'展示暂停 · 仍在采集':'实时采集')}};
$('speed').onchange=e=>control('speed',{speed:parseFloat(e.target.value)});
$('seek').onpointerdown=()=>drag=true;
$('seek').onchange=e=>{drag=false;control('seek',{pos:state.total*e.target.value/1000})};
$('seek').onpointerup=()=>drag=false;
$('record').onclick=()=>control('record');
$('screen').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
$('lab').onclick=()=>{freeze=false;txt('panelMsg','');$('panel').showModal()};
$('exit').onclick=()=>$('panel').close();
for(const op of ['manual','auto','move','timer'])$(op).onclick=()=>control(op,{g:+$('target').value});
function path(data,index,x,y){
 let d='',last=null;
 for(const p of data){
 if(p[index]==null){last=null;continue}
 d+=(last==null||p[0]-last>3?'M':'L')+x(p[0]).toFixed(1)+' '+y(p[index]).toFixed(1)+' ';last=p[0]}
 return d
}
function graph(id,s,exporting=false){
 const opt=$('metric').value, isW=id==='weight',hum=opt==='rh',single=!isW&&['bowl','fps'].includes(opt),i=isW?1:single?(opt==='bowl'?2:7):hum?5:3,span=+$('span').value;
 const points=s.points.filter(p=>p[0]>=s.t-span),vs=points.flatMap(p=>p.slice(i,i+(single?1:2))).filter(Number.isFinite);
 const w=exporting?1100:Math.max(280,$(id).clientWidth),h=exporting?500:Math.max(130,$(id).clientHeight),top=exporting?96:36;
 const title=isW?'双路重量 (g)':single?(i===2?'猫碗重量 (g)':'相邻报告间帧率 (FPS)'):hum?'环境湿度 (%RH)':'环境温度 (°C)';
 const names=isW?['粮仓','猫碗']:single?[i===2?'猫碗':'帧率']:['室内','粮仓'];
 let end=Math.max(span,s.t),lo=Math.min(...vs),hi=Math.max(...vs),pad=Math.max(.25,(hi-lo)/9);
 lo-=pad;hi+=pad;
 const x=t=>52+(t-end+span)*(w-68)/span,y=v=>top+(hi-v)*(h-top-32)/(hi-lo);
 let svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '+w+' '+h+'" font-family="Microsoft YaHei,Noto Sans CJK SC,sans-serif" font-size="'+(exporting?16:12)+'" fill="#5a7475"><rect width="100%" height="100%" fill="white"/>';
 if(exporting)svg+='<text x="14" y="26" font-size="22" fill="#173d38">'+title+'</text><text x="14" y="52">'+esc((s.mode==='replay'?'历史回放':'实时采集')+' · '+s.name+' · '+(s.a.profile||'未识别')+' · 演示端只读 '+(s.rec||''))+'</text>';
 for(let k=0;k<names.length;k++)svg+='<circle cx="'+(13+k*90)+'" cy="'+(top-18)+'" r="4" fill="'+colors[single&&i===2?1:k]+'"/><text x="'+(24+k*90)+'" y="'+(top-14)+'">'+names[k]+'</text>';
 svg+='<text x="'+(w-12)+'" y="'+(top-14)+'" text-anchor="end">时间 / s</text>';
 if(vs.length){
 for(let k=0;k<=3;k++){
 let val=lo+(hi-lo)*k/3;
 svg+='<path stroke="#dfebe7" d="M52 '+y(val)+'H'+(w-16)+'"/><text x="46" text-anchor="end" y="'+(y(val)+4)+'">'+num(val,hi-lo<1?2:Math.abs(val)>=100?0:1)+'</text>'}
 for(let k=0;k<=4;k++){let t=end-span+k*span/4;svg+='<text x="'+x(t)+'" y="'+(h-7)+'" text-anchor="middle">'+Math.round(t)+'</text>'}
 for(let k=0;k<names.length;k++){
 const ps=points.filter(p=>p[i+k]!=null),last=ps[ps.length-1];
 svg+='<path d="'+path(points,i+k,x,y)+'" stroke="'+colors[single&&i===2?1:k]+'" fill="none" stroke-linejoin="round" stroke-width="2.3"/>';
 if(last)svg+='<circle cx="'+x(last[0])+'" cy="'+y(last[i+k])+'" r="3.5" fill="'+colors[single&&i===2?1:k]+'"/>'}
 }else svg+='<text text-anchor="middle" x="50%" y="57%">'+(isW?'暂无有效称重数据':single?'暂无有效数据':'当前记录没有温湿度数值')+'</text>';
 return svg+'</svg>'
}
for(let b of document.querySelectorAll('[data-plot]'))b.onclick=()=>{
 let url=URL.createObjectURL(new Blob([graph(b.dataset.plot,state,true)],{type:'image/svg+xml'})),a=document.createElement('a');
 a.href=url;a.download='PetFeeder-'+b.dataset.plot+'-'+Date.now()+'.svg';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
for(const id of ['span','metric'])$(id).onchange=()=>{if(state)render(state)};
function spark(s,i){
 let pts=s.points.filter(p=>p[0]>=s.t-60),vs=pts.map(p=>p[i]).filter(Number.isFinite);
 if(vs.length<2)return '';
 let lo=Math.min(...vs),hi=Math.max(...vs);
 return '<svg class="spark" viewBox="0 0 120 36"><path stroke="'+colors[i-1]+'" stroke-width="2" fill="none" d="'+path(pts,i,t=>1+(t-pts[0][0])*118/Math.max(s.t-pts[0][0],1),v=>31-26*(v-lo)/Math.max(hi-lo,.12))+'"/></svg>'
}
function render(s){
 if(!state||state.name!==s.name||state.a.profile!==s.a.profile)$('metric').value=s.a.profile==='DEMO-01-SENSE'?'temp':'bowl';
 state=s;const a=s.a,L=s.mode==='live',R=s.mode==='replay',sense=a.profile==='DEMO-01-SENSE';
 if(R&&[...$('files').options].some(o=>o.value===s.name)&&!$('files').dataset.changed)$('files').value=s.name;
 txt('mode',L?'● 实时采集':R?(s.play?'▶ 历史回放':'Ⅱ 回放暂停'):'未连接');
 $('mode').className='pill '+(L?'live':'');
 txt('connect',L?'断开':'连接');$('port').disabled=L;
 txt('pause',R&&!s.play?(s.t>=s.total?'重播':'继续'):'暂停');$('pause').disabled=!L&&!R;
 $('seek').disabled=$('speed').disabled=!R;
 $('speed').value=s.speed+'×';
 if(!drag)$('seek').value=s.total?1000*s.t/s.total:0;
 txt('elapsed',duration(s.t)+(R?' / '+duration(s.total):''));
 $('record').disabled=!L;txt('record',s.rec?'■ 停止记录':'● 记录');$('record').className=s.rec?'err':'';
 txt('source',s.name+'　·　'+(a.profile||'日志兼容模式')+'　·　运行 '+duration(a.ms/1000));
 const err=s.msg||a.fault||(a.age==null?'等待数据':a.age>2.5?'数据过期':a.hv===0||a.bv===0?'称重无效或过期':a.rv===0||a.tv===0?'环境无效或过期':'');
 txt('health',err||(R&&!s.play?'历史快照':'数据更新中'));$('health').className=err?'err':'ok';
 txt('presence',({1:'区域无宠物',2:'宠物在区域内'})[a.presence]||'区域状态未知');
 txt('frame','FRAME  '+(a.frame??'--'));txt('frameAge',a.v_age!=null?num(a.v_age)+' s':'--');
 const show=s.image!=null;
 $('photo').hidden=!show;$('placeholder').hidden=show;
 txt('noimg',sense?'等待设备预览':'图像未接入');
 txt('roiArea',(show?'ROI · 预览帧 '+s.image:'ROI · 范围示意')+'　下 1/3');
 if(show&&lastImg!==s.name+s.image){lastImg=s.name+s.image;$('photo').src='/photo?f='+s.image}
 $('stats').innerHTML=[['帧率 FPS',num(a.fps,2)],['推理 ms',num(a.infer)],['最高置信度',num(a.score,2)],['ROI 命中',a.roi==null?'--':a.roi?'是':'否']].map(([k,v])=>'<div><small>'+k+'</small><b>'+v+'</b></div>').join('');
 $('sensors').innerHTML=['粮仓重量','猫碗重量','室内温湿度','粮仓温湿度'].map((label,i)=>{
 const k='hbrt'[i],w=i<2,valid=a[k+'v'],n=a[k],have=w?n!=null:a[k+'temp']!=null;
 let status=have?(w?(a[k+'s']?'稳定':'变化中'):'有效'):valid?'仅有效标志':valid===0?'无效 / 过期':'暂无数据';
 let detail=w?((a[k+'c']==null?'标定未知':a[k+'c']?'已标定':'未标定')+' · Rev '+(a[k+'rev']??'--')):(!have&&!sense?'旧协议未输出数值':'SHT40 · '+(i===2?'ROOM':'TANK'));
 return '<article class="metric"><div class="heading"><i class="dot '+(i%2?'orange':'')+'"></i><h2>'+label+'</h2><small class="'+(have?'ok':'')+'">'+status+'</small></div>'+
 (w?'<div class="row"><div class="value">'+fmt(n,'g',2)+'</div>'+spark(s,i+1)+'</div>':'<div class="value duo"><div>'+fmt(a[k+'temp'],'°C',1)+'</div><div>'+fmt(a[k+'rh'],'%RH',1)+'</div></div>')+
 '<div class="row"><small>'+detail+'</small><small>'+num(a[k+'_age'])+' s</small></div></article>'}).join('');
 for(const id of ['weight','env'])$(id).innerHTML=graph(id,s);
 txt('ec',s.rec?'记录中':'最近 '+s.events.length+' 条');
 $('events').innerHTML=[...s.events].reverse().map(([t,v])=>'<div class="ev"><time>'+duration(t)+'</time>'+esc(v)+'</div>').join('');
 txt('detail','内部空闲 '+num(a.heap/1024,0)+' KiB　 PSRAM '+num(a.psram/1048576,2)+' MiB　 异常行 '+a.bad+'　 TX 丢弃 '+(a.drops??'--')+(s.rec?'　记录 '+s.rec:''));
 for(let id of ['auto','manual','timer','move'])$(id).disabled=!L;
 txt('auto',s.auto?'停止自动判断':'开启自动判断');txt('timer',s.timer!=null?'取消定时 '+s.timer+' s':'30 秒后请求');
 txt('move',s.job?'取消实验':'锁定初值并记录');
 let j=s.job;
 $('experiment').innerHTML=!L?'历史记录只读。连接实时设备后才能开展人工实验。':j?
 '请手动从粮仓转移 <b>'+j.target+' g</b> 至猫碗 · '+duration(s.t-j.t)+'<br>粮仓减少 <b>'+num(j.loss,2)+' g</b>　猫碗增加 <b>'+num(j.gain,2)+' g</b>　差异 <b>'+num(j.diff,2)+' g</b><br>稳定进度 '+j.count+' / 3，完成后请停止记录。':
 '当前粮仓 '+num(a.h,2)+' g　猫碗 '+num(a.b,2)+' g。双路稳定后锁定初值，再手动移粮。';
 $('history').innerHTML=[...s.history].reverse().map(e=>'<div class="ev">'+esc(e.host_time.slice(11,19)+' '+e.kind+' '+e.target+' g · '+e.result+(e.diff!=null?' · 减 '+e.loss+' g / 增 '+e.gain+' g / 差 '+e.diff+' g':''))+'</div>').join('')||'暂无实验记录';
}
$('files').onchange=()=>{$('files').dataset.changed='1'};
async function refresh(){
 if(busy)return;busy=true;
 try{let j=await (await fetch('/api',{signal:AbortSignal.timeout(2500)})).json();
 if(!freeze||j.mode!=='live'||j.a.fault||j.a.age>2.5){freeze=false;render(j)}}
 catch(e){if(state)render({...state,mode:'idle',name:'服务不可用',a:{},image:null,points:[],job:null,rec:''});txt('mode','服务不可用');txt('health','已断开 · 请检查本地服务');$('health').className='err'}
 finally{busy=false}
}
files();refresh();setInterval(refresh,400);setInterval(()=>txt('clock',new Date().toLocaleTimeString('zh-CN',{hour12:false})),500)
