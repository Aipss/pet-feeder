const api=require('../services/api')
Page({
  data:{grams:'20',busy:false,msg:'',rows:[],error:''},
  onShow(){return this.load()},
  load(){return api.call('events').then(rows=>this.setData({rows:rows.slice(0,10).map(api.event),error:''})).catch(error=>this.setData({error}))},
  input(e){this.setData({grams:e.detail.value})},
  submit(){
    if(this.data.busy)return
    const g=Number(this.data.grams)
    if(!Number.isInteger(g)||g<5||g>50)return this.setData({msg:'请输入 5 至 50 的整数'})
    this.setData({busy:true})
    wx.showModal({title:'确认模拟喂食 '+g+' g？',content:'模拟请求，未驱动真实舵机',
      success:r=>r.confirm?this.send(g):this.setData({busy:false}),
      fail:()=>this.setData({busy:false,msg:'未能确认'})})
  },
  send(g){
    const id='manual-'+Date.now()+'-'+Math.random().toString(36).slice(2)
    this.setData({msg:'REQUESTED · 发送中',id})
    const body={mode:'SIMULATED',target_g:g,request_id:id,expires_at:new Date(Date.now()+60000).toISOString()}
    return api.call('feed','POST',body).then(e=>this.setData({msg:api.event(e).label+' · '+e.reason}))
      .catch(err=>this.setData({msg:err+'，受理结果未知，请核对记录'}))
      .then(()=>{this.setData({busy:false});return this.load()})
  }
})
