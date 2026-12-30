const api=require('../services/api')
Page({
  data:Object.assign(api.form(),{remote:api.remotePlans,busy:false,id:'',msg:'',rows:[],error:'',receipt:null}),
  onShow(){return api.syncForm(this).then(()=>this.load()).catch(error=>this.setData({error,rows:[]}))},
  load(){return api.call('events').then(rows=>this.setData({rows:rows.slice(0,10).map(api.event),error:''})).catch(error=>this.setData({error}))},
  input(e){this.edited=true;this.setData({receipt:null,grams:e.detail.value,id:'',msg:''})},
  submit(){
    if(this.data.busy)return
    const g=api.grams(this.data.grams)
    if(g===null)return this.setData({msg:'请输入 '+this.data.range+' 整克，步长 '+this.data.step+' g'})
    this.setData({busy:true,msg:'',id:'',receipt:null})
    wx.showModal({title:'确认模拟喂食 '+g+' g？',content:'仅模拟受理，不会出粮。范围 '+this.data.range+'，仅限整数。',
      success:r=>r.confirm?this.send(g):this.setData({busy:false}),
      fail:()=>this.setData({busy:false,msg:'未能确认'})})
  },
  send(g){
    const id='manual-'+Date.now()+'-'+Math.random().toString(36).slice(2)
    this.setData({msg:'REQUESTED · 发送中',id})
    const body={mode:'SIMULATED',target_g:g,request_id:id,expires_at:new Date(Date.now()+60000).toISOString()}
    return api.call('feed','POST',body).then(e=>this.setData({msg:api.event(e).label,receipt:api.event(e)}))
      .catch(err=>this.setData({msg:err+'，受理结果未知，请核对记录'}))
      .then(()=>{this.setData({busy:false});return this.load()})
  }
})
