const {profile,base}=require('./config')
const remotePlans=profile==='ONENET_LIVE' && base==='http://127.0.0.1:8768'
const interval = 5000
function call(path, method='GET', data, mode='LIVE_LOCKED') {
  return new Promise((resolve,reject)=>wx.request({
    url:base+'/api/'+path, method, data, timeout:8000,
    header:Object.assign({'X-Pet':'1','content-type':'application/json'},remotePlans?{'X-C07':mode}:{}),
    success(r){
      if(r.statusCode===200){
        if(path==='status'){
          const staging=remotePlans && r.data.source==='STAGING' && r.data.cloud_dispatch===false
          if(profile==='ONENET_LIVE' && r.data.source!=='LIVE' && !staging)return reject('数据源不符，已停止显示')
          try{setLimits(r.data.capabilities)}catch(error){return reject(error)}
        }
        resolve(r.data)
      }
      else {
        const d=r.data||{}
        const msg={OFFLINE:'设备离线',EXPIRED:'授权已过期',FORBIDDEN:'查询权限不足',
          AUTH:'鉴权失败',SCOPE:'产品授权范围不符',CONFIG:'代理尚未配置授权',
          RATE_LIMIT:'云端限流，请稍后重试',TIMEOUT:'云端查询超时'}
        reject((d.source||'')+' '+(msg[d.error_code]||d.error||'代理错误'))
      }
    },
    fail(e){reject(/timeout/i.test(e.errMsg)?'请求超时':profile==='D01_HOST'?'D01 连接失败，请检查 SSH 隧道和模拟服务':'无法连接本地代理')}
  }))
}
function stamp(v){return v?v.slice(0,19).replace('T',' '):'未知'}
const labels={REQUESTED:'发送中',ACCEPTED_SIMULATED:'模拟受理',REJECTED:'已拒绝',EXPIRED:'已过期',FAILED:'失败'}
function event(e){
  if(e.mode==='LIVE_LOCKED'){
    const label=({PENDING:'待发送',SENDING:'发送中，送达未确认',DEVICE_LOCKED:'请求已送达，设备已响应 · 执行器锁定，未出粮',
      NO_REPLY:'未取得设备回执',EXPIRED:'过期未发',CANCELLED:'已取消'})[e.status]||'设备状态未知'
    return Object.assign({},e,{when:stamp(e.created_at),label,origin:'定时通知',details:[]})
  }
  const d=e.d01
  const result=d&&d.result
  const request=labels[e.status]||e.status
  let label=request
  const details=[]
  if(d){
    const denied=d.decision&&d.decision!=='ACCEPTED'
    if(denied)label='D01 模拟拒绝'
    else if(result&&result.status==='FAILED')label='模拟执行失败'
    else if(d.decision==='ACCEPTED'&&result&&result.status==='COMPLETED'&&e.status==='ACCEPTED_SIMULATED')label='模拟喂食完成'
    details.push('请求 · '+request+'　D01 仲裁 · '+(d.decision||'未知'))
    if(denied&&d.reason)details.push('拒绝原因 · '+d.reason)
    if(result&&!denied){
      details.push('模拟执行 · '+(result.status||'未知')+(result.reason?' / '+result.reason:''))
      for(const [key,title] of [['bowl_gain_g','模拟猫碗增重'],['hopper_loss_g','模拟粮仓减重']]){
        if(Number.isFinite(result[key]))details.push(title+' '+result[key]+' g')
      }
      for(const [key,title] of [['stop_confirmed','模拟停止'],['weight_confirmed','模拟重量']]){
        const v=result[key]
        if([0,1,false,true].includes(v))details.push(title+(v?'已确认':'未确认'))
      }
    }
  }
  return Object.assign({},e,{details,when:stamp(e.created_at),label,origin:e.source==='SCHEDULE'?'定时':'手动'})
}
const fallback={min_target_g:5,max_target_g:20,default_target_g:20,step_g:1}
let limits=fallback
function setLimits(c){
  if(!c){limits=fallback;return}
  const {min_target_g:a,max_target_g:b,default_target_g:d,step_g:k}=c
  if(![a,b,d,k].every(Number.isInteger)||a<5||b>20||d<a||d>b||k<1||(d-a)%k)throw '设备重量约束不兼容'
  limits=c
}
function form(){
  const {min_target_g:a,max_target_g:b,default_target_g:d,step_g:k}=limits
  return {range:a+'–'+b+' g',step:k,grams:String(d),profile}
}
function grams(value){
  if(!/^[0-9]+$/.test(String(value)))return null
  const n=Number(value)
  const {min_target_g:a,max_target_g:b,step_g:k}=limits
  return n>=a&&n<=b&&(n-a)%k===0?n:null
}
function syncForm(page){
  return call('status').then(()=>{
    const f=form()
    if(page.edited||page.data.id)delete f.grams
    page.setData(f)
  })
}
module.exports={remotePlans,grams,call,interval,stamp,event,form,syncForm,profile}
