const api=require('../services/api')
function show(n){return n==null?'—':n}
function display(s){
  return Object.assign({},s,{
    when:s.source==='REPLAY'?'启动后 '+s.boot_ms/1000+' 秒 · 帧 '+s.frame:api.stamp(s.timestamp),
    hopper:show(s.hopper_weight_g), bowl:show(s.bowl_weight_g),
    temp:show(s.temperature_c), humidity:show(s.humidity_rh),
    presence:s.pet_present==null?'未知':s.pet_present?'在场':'未在场',
    behavior:({EATING:'进食中',NOT_EATING:'未进食'})[s.eating]||'未知',
    fed:api.stamp(s.last_feed_at), actual:show(s.last_actual_g),
    fault:s.fault_active==null?'未知':s.fault_active?'有故障':'无故障',
    link:s.source!=='LIVE'?'非实时设备':s.stale?'数据过期':({ONLINE:'在线',OFFLINE:'离线'})[s.connection]||'在线状态未知'
  })
}
Page({
  data:{busy:false,s:null,error:''},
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
