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
  const vis=s.behavior_source==='VIS02_RULE_A'&&s.data_source==='SYNTHETIC_SCENARIO'
  const live=s.source==='LIVE'
  const value=k=>live&&s.valid&&s.valid[k]===false?null:s[k]
  const fields={hopper_weight_g:'粮仓',bowl_weight_g:'猫碗',temperature_c:'温度',
    humidity_rh:'湿度',pet_present:'宠物',fault_active:'故障'}
  const reports=live?Object.keys(fields).map(k=>{
    const stamp=(s.reported_at||{})[k]
    const state=!stamp?'无上报':(s.field_stale||{})[k]?(value(k)==null?'过期 · 无效':'过期'):value(k)==null?'无效':'有效'
    return {key:k,title:fields[k],time:stamp?api.stamp(stamp):'—',state}
  }):[]
  const stale=k=>live&&((s.field_stale||{})[k]===undefined?s.stale:s.field_stale[k])
  const flags=s.reported_flags||{}
  const names={vision_valid:'视觉数据',pet_present:'宠物在场',hopper_weight_valid:'粮仓称重',
    bowl_weight_valid:'猫碗称重',environment_valid:'环境监测',fault_active:'故障状态'}
  const properties=live?Object.keys(names).filter(k=>Object.prototype.hasOwnProperty.call(flags,k)).map(k=>{
    const v=flags[k],stamp=(s.reported_at||{})[k]
    const old=stale(k)||(k==='pet_present'&&v!=null&&value(k)==null)
    const label=v==null?'未知':k==='pet_present'?(v?'检测到':'未检测到'):
      k==='fault_active'?(v?'报告故障':'未报告故障'):(v?'有效':'无效')
    return {key:k,title:names[k],label:(old?'历史':'')+label,old,
      time:stamp?stamp.split('+')[0].slice(0,23).replace('T',' '):'—'}
  }):[]
  const pet=stale('pet_present')?null:value('pet_present')
  const behavior=({EATING:'进食中',NOT_EATING:'未进食'})[s.eating]||'未知'
  function weight(key){
    const n=value(key+'_weight_g')
    if(!d01)return show(n)
    return w.synchronized&&w[key]&&w[key].valid&&Number.isFinite(n)?n.toFixed(2):'—'
  }
  return Object.assign({},s,{
    vis,reports,d01,properties,live,sourceLabel:s.source==='STAGING'?'预部署 · 尚未同步':vis?'VIS02 合成场景 · REPLAY':d01?'D01 历史称重回放 · REPLAY':({REPLAY:'历史回放 · REPLAY',MOCK:'模拟数据 · MOCK',LIVE:'OneNET 云端 · LIVE'})[s.source]||s.source,
    hopperState:d01?channel(w,'hopper'):'',
    bowlState:d01?channel(w,'bowl'):'',
    when:d01?'配对 #'+s.frame+' · 启动后 '+(s.boot_ms/1000).toFixed(3)+' 秒':s.source==='REPLAY'?'启动后 '+s.boot_ms/1000+' 秒 · 帧 '+s.frame:api.stamp(s.timestamp),
    hopper:weight('hopper'), bowl:weight('bowl'),
    temp:show(value('temperature_c')), humidity:show(value('humidity_rh')),
    presence:pet==null?'未知':pet?'在场':'未在场',
    behavior:vis?'规则 A 推断 · '+behavior:behavior,
    candidate:({EATING:'下降候选',NOT_EATING:'未命中'})[s.rule_b_state]||'未知',
    fed:api.stamp(s.last_feed_at), actual:show(s.last_actual_g),
    fault:stale('fault_active')||value('fault_active')==null?'未知':s.fault_active?'有故障':'无故障',
    link:s.source!=='LIVE'?'非实时设备':({ONLINE:'在线',OFFLINE:'离线'})[s.connection]||'在线状态未知'
  })
}
Page({
  toggleDetails(){
    const expanded=!this.data.expanded
    this.setData({expanded},()=>{
      if(expanded)wx.pageScrollTo({selector:'#cloud-details',duration:180})
      else wx.pageScrollTo({scrollTop:0,duration:180})
    })
  },
  data:{expanded:false,profile:api.profile,busy:false,s:null,error:''},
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
