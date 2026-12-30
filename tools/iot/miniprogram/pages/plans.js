const api=require('../services/api')
const remote=api.remotePlans
function syncLabel(s){
  if(s.label==='SYNCED')return '设备已确认计划 · '+api.stamp(s.checked_at)
  if(s.label==='PENDING')return '计划已保存，等待设备确认'
  return '设备同步未确认 · '+s.label
}
const empty={id:null,time:'08:00',grams:'20',enabled:false}
function body(p,enabled){return {time:p.time,target_g:p.target_g,enabled}}
Page({
  data:Object.assign({remote,mode:'',syncText:'',rows:[],busy:false,error:''},empty,api.form()),
  onShow(){this.visible=true;if(remote)return this.load();api.syncForm(this).then(()=>{if(this.visible)this.load()}).catch(error=>this.setData({error,rows:[]}))},
  onHide(){this.visible=false;clearTimeout(this.timer)},
  onUnload(){this.onHide()},
  load(){
    if(this.loading){this.again=true;return}
    this.loading=true
    clearTimeout(this.timer)
    return api.call(remote?'c07/plans':'schedules').then(data=>{
      if(!remote)return data
      const staging=data.mode==='STAGING' && data.cloud_dispatch===false
      if((!staging && data.mode!=='LIVE_LOCKED')||!Array.isArray(data.rows)||!data.snapshot)throw '计划服务不匹配'
      if(this.boundMode && this.boundMode!==data.mode)throw '服务模式已切换，请重新打开计划页'
      this.boundMode=data.mode
      this.setData({mode:data.mode,syncText:staging?'预部署 · 计划仅保存在本机，尚未同步':syncLabel(data.snapshot)})
      return data.rows
    }).then(rows=>this.setData({error:'',rows:rows.map(p=>Object.assign({},p,{
      blocked:api.grams(p.target_g)===null||p.compatible===false||!!p.blocked_reason,
      nextText:api.grams(p.target_g)===null||p.compatible===false||!!p.blocked_reason?'已拦截':p.enabled?api.stamp(p.next):'已停用',
      lastText:p.last?api.stamp(p.last.created_at)+' · '+api.event(p.last).label:'暂无'
    }))})).catch(error=>this.setData({error,rows:[],syncText:'',mode:''})).then(()=>{
      this.loading=false
      if(this.visible)this.timer=setTimeout(()=>this.load(),this.again?0:api.interval)
      this.again=false
    })
  },
  input(e){this.edited=true;this.setData({[e.currentTarget.dataset.key]:e.detail.value})},
  reset(){this.edited=false;this.setData(Object.assign({},empty,api.form()))},
  sample(e){this.setData(Object.assign({},empty,api.form(),{time:e.currentTarget.dataset.time}))},
  pick(e){return this.data.rows[e.currentTarget.dataset.index]},
  edit(e){
    const p=this.pick(e)
    this.setData({id:p.id,time:p.time,grams:String(p.target_g),enabled:p.enabled})
    wx.pageScrollTo({scrollTop:0})
  },
  save(){
    const {time,grams,id,enabled}=this.data
    const g=api.grams(grams)
    if(g===null)return wx.showToast({title:'请输入 '+this.data.range+' 整克',icon:'none'})
    return this.write(id,id?'PUT':'POST',{time,target_g:g,enabled})
  },
  toggle(e){const p=this.pick(e);if(p.blocked)return;return this.write(p.id,'PUT',body(p,e.detail.value))},
  remove(e){
    const p=this.pick(e)
    wx.showModal({title:'删除 '+p.time+' 的计划？',success:r=>{if(r.confirm)this.write(p.id,'DELETE')}})
  },
  write(id,method,p){
    if(this.data.busy || (remote && !this.data.mode))return
    this.setData({busy:true})
    return api.call((remote?'c07/schedules':'schedules')+(id?'/'+id:''),method,p,this.data.mode).then(()=>{
      if(id===this.data.id)this.reset()
      wx.showToast({title:this.data.mode==='STAGING'?'预部署已保存，尚未同步':remote?'服务器已保存':'已更新'})
    }).catch(title=>wx.showToast({title,icon:'none'})).then(()=>{
      this.setData({busy:false})
      return this.load()
    })
  }
})
