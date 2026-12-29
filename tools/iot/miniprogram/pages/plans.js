const api=require('../services/api')
const empty={id:null,time:'08:00',grams:'20',enabled:false}
function body(p,enabled){return {time:p.time,target_g:p.target_g,enabled}}
Page({
  data:Object.assign({rows:[],busy:false,error:''},empty),
  onShow(){this.visible=true;this.load()},
  onHide(){this.visible=false;clearTimeout(this.timer)},
  onUnload(){this.onHide()},
  load(){
    if(this.loading){this.again=true;return}
    this.loading=true
    clearTimeout(this.timer)
    return api.call('schedules').then(rows=>this.setData({error:'',rows:rows.map(p=>Object.assign({},p,{
      nextText:p.enabled?api.stamp(p.next):'已停用',
      lastText:p.last?api.stamp(p.last.created_at)+' · '+api.event(p.last).label:'暂无'
    }))})).catch(error=>this.setData({error})).then(()=>{
      this.loading=false
      if(this.visible)this.timer=setTimeout(()=>this.load(),this.again?0:api.interval)
      this.again=false
    })
  },
  input(e){this.setData({[e.currentTarget.dataset.key]:e.detail.value})},
  reset(){this.setData(empty)},
  sample(e){this.setData(Object.assign({},empty,{time:e.currentTarget.dataset.time}))},
  pick(e){return this.data.rows[e.currentTarget.dataset.index]},
  edit(e){
    const p=this.pick(e)
    this.setData({id:p.id,time:p.time,grams:String(p.target_g),enabled:p.enabled})
    wx.pageScrollTo({scrollTop:0})
  },
  save(){
    const {time,grams,id,enabled}=this.data
    const g=Number(grams)
    if(!Number.isInteger(g)||g<5||g>50)return wx.showToast({title:'请输入 5–50 整克',icon:'none'})
    return this.write(id,id?'PUT':'POST',{time,target_g:g,enabled})
  },
  toggle(e){const p=this.pick(e);return this.write(p.id,'PUT',body(p,e.detail.value))},
  remove(e){
    const p=this.pick(e)
    wx.showModal({title:'删除 '+p.time+' 的计划？',success:r=>{if(r.confirm)this.write(p.id,'DELETE')}})
  },
  write(id,method,p){
    if(this.data.busy)return
    this.setData({busy:true})
    return api.call('schedules'+(id?'/'+id:''),method,p).then(()=>{
      if(id===this.data.id)this.reset()
      wx.showToast({title:'已更新'})
    }).catch(title=>wx.showToast({title,icon:'none'})).then(()=>{
      this.setData({busy:false})
      return this.load()
    })
  }
})
