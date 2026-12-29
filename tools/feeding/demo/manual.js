'use strict';
const fields='seconds,h,b,hms,bms,hv,bv,hs,bs,hc,bc,hrev,brev';
function parseFile(text){
 const [head,...lines]=text.trim().split(/\r?\n/), keys=head.split(',');
 if(!fields.split(',').every(k=>keys.includes(k))||new Set(keys).size!==keys.length)throw Error('缺少 DEMO 双路字段');
 let prev;
 return lines.map(line=>{
  const a=line.split(','),r={};
  if(a.length!==keys.length)throw Error('请使用规范化 CSV');
  for(let k of fields.split(',')){
   let v=a[keys.indexOf(k)];
   if(!v.trim()||!Number.isFinite(+v))throw Error('缺失或非数值');
   r[k]=+v;
  }
  if(r.hrev!==7||r.brev!==12||[r.hv,r.bv,r.hc,r.bc].some(v=>v!==1)||![r.hs,r.bs].every(v=>v===0||v===1)||
   Math.min(r.seconds,r.hms,r.bms)<0||Math.abs(r.hms-r.bms)>250||
   (prev&&(!(r.seconds>prev.seconds)||r.seconds-prev.seconds>2.5||['hms','bms'].some(k=>r[k]<=prev[k]||r[k]-prev[k]>2500))))throw Error('无效、不同步、重复、断流或版本变化');
  prev=r;return r;
 });
}
function transfer(rows,start,end){
 const sel=rows.filter(r=>r.seconds>=start&&r.seconds<=end);
 if(sel.length<7)throw Error('区间至少 7 对');
 function baseline(slice){
  if(slice.some(r=>!r.hs||!r.bs)||slice.at(-1).seconds-slice[0].seconds<2)throw Error('两端需各 3 对稳定值，跨度至少 2 秒');
  return ['h','b'].map(k=>{
   let x=slice.map(r=>r[k]);
   if(Math.max(...x)-Math.min(...x)>1)throw Error('端点波动过大');
   return x.reduce((a,b)=>a+b)/3;
  });
 }
 let [H0,B0]=baseline(sel.slice(0,3)),[H1,B1]=baseline(sel.slice(-3));
 let loss=H0-H1,gain=B1-B0,error=gain-20,residual=loss-gain;
 return {start:sel[0].seconds,end:sel.at(-1).seconds,H0,B0,H1,B1,hopper_loss_g:loss,bowl_gain_g:gain,target_error_g:error,abs_error_g:Math.abs(error),balance_residual_g:residual,pass:Math.abs(error)<=2+1e-9&&Math.abs(residual)<=3+1e-9};
}
if(typeof module!=='undefined')module.exports={parseFile,transfer};
