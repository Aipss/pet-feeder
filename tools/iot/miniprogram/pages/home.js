const api=require('../services/api')
function show(n){return n==null?'—':n}
function channel(w,key){
  const ch=w[key]
  if(!ch||!ch.valid)return '读数无效'
  if(!w.synchronized)return '未同步'
  return (ch.stable?'稳定':'未稳定')+' · '+(ch.calibrated?'已标定':'未标定')
}
function display(s){
  const d01=s.data_source==='D01_REAL_HISTORY'
  const w=s.weights||{}
  function weight(key){
    const n=s[key+'_weight_g']
    if(!d01)return show(n)
    return w.synchronized&&w[key]&&w[key].valid&&Number.isFinite(n)?n.toFixed(2):'—'
  }
  return Object.assign({},s,{
    d01,sourceLabel:d01?'D01 历史称重回放 · REPLAY':({REPLAY:'历史回放 · REPLAY',MOCK:'模拟数据 · MOCK',LIVE:'云端数据 · LIVE'})[s.source]||s.source,
    hopperState:d01?channel(w,'hopper'):'',
    bowlState:d01?channel(w,'bowl'):'',
    when:d01?'配对 #'+s.frame+' · 启动后 '+(s.boot_ms/1000).toFixed(3)+' 秒':s.source==='REPLAY'?'启动后 '+s.boot_ms/1000+' 秒 · 帧 '+s.frame:api.stamp(s.timestamp),
    hopper:weight('hopper'), bowl:weight('bowl'),
    temp:show(s.temperature_c), humidity:show(s.humidity_rh),
    presence:s.pet_present==null?'未知':s.pet_present?'在场':'未在场',
    behavior:({EATING:'进食中',NOT_EATING:'未进食'})[s.eating]||'未知',
    fed:api.stamp(s.last_feed_at), actual:show(s.last_actual_g),
    fault:s.fault_active==null?'未知':s.fault_active?'有故障':'无故障',
    link:s.source!=='LIVE'?'非实时设备':s.stale?'数据过期':({ONLINE:'在线',OFFLINE:'离线'})[s.connection]||'在线状态未知'
  })
}
Page({
  data:{profile:api.profile,busy:false,s:null,error:''},
  onShow(){this.visible=true;this.refresh()},
  onHide(){this.visible=false;clearTimeout(this.timer)},
  onUnload(){this.onHide()},
  refresh(){
    if(this.data.busy)return
    clearTimeout(this.timer)
    this.setData({busy:true})
    return api.call('status').then(s=>this.setData({s:display(s),error:''}))
      .catch(error=>this.setData({error,s:null})).then(()=>{
        this.setData({busy:false})
        if(this.visible)this.timer=setTimeout(()=>this.refresh(),api.interval)
      })
  }
})
