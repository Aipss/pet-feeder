// Standalone historical playback. No server or serial access.
let clip=0,idx=0,playing=false,speed=1,offset=performance.now();
for(let id of ['port','connect','lab','record'])$(id).hidden=true;
document.querySelector('a').hidden=true;
$('files').replaceChildren(...clips.map((c,i)=>new Option(c.title,i)));
function display(){
 const c=clips[clip],row=c.rows[idx],t=row[0];
 render({name:c.file,mode:'replay',play:playing,t,total:c.rows.at(-1)[0],speed,a:row[1],
 points:c.points.filter(p=>p[0]<=t&&p[0]>=t-300),events:c.events.filter(p=>p[0]<=t).slice(-14),history:[]});
 txt('clock','离线回放');
}
$('files').onchange=()=>{$('files').dataset.changed='1'};
$('replay').onclick=()=>{clip=+$('files').value;idx=0;playing=true;offset=performance.now();display()};
$('pause').onclick=()=>{if(idx===clips[clip].rows.length-1)idx=0;playing=!playing;offset=performance.now();display()};
$('speed').onchange=e=>{speed=parseFloat(e.target.value);display()};
$('seek').oninput=e=>{drag=false;idx=Math.round((clips[clip].rows.length-1)*e.target.value/1000);display()};
$('seek').onchange=$('seek').oninput;
idx=Math.min(131,clips[0].rows.length-1);
display();
setInterval(()=>{
 if(!playing)return;
 let now=performance.now(),n=Math.floor((now-offset)*speed/500);
 if(!n)return;
 offset+=n*500/speed;idx=Math.min(idx+n,clips[clip].rows.length-1);
 if(idx===clips[clip].rows.length-1)playing=false;
 display()
},80);
