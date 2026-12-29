const api=require('../services/api')
Page({
  data:{days:[],rows:[],photos:[],error:''},
  onShow(){
    return api.call('history').then(h=>{
      const rows=h.events.map(api.event)
      const days=h.days.map(day=>({day:day.slice(5),g:rows.reduce((a,e)=>
        e.mode==='SIMULATED'&&e.status==='ACCEPTED_SIMULATED'&&e.when.startsWith(day)?a+e.target_g:a,0)}))
      const max=Math.max(1,...days.map(d=>d.g))
      days.forEach((d,i)=>{
        d.y=140-112*d.g/max
        if(i){
          // The line pivots around its right end.
          const dy=d.y-days[i-1].y
          d.line='width:'+Math.sqrt(6400+dy*dy)+'rpx;transform:rotate('+Math.atan2(dy,80)+'rad)'
        }
      })
      this.setData({days,rows,photos:h.photos,error:''})
    }).catch(error=>this.setData({error,days:[],rows:[],photos:[]}))
  }
})
