const base = 'http://127.0.0.1:8765'
const interval = 5000
function call(path, method='GET', data) {
  return new Promise((resolve,reject)=>wx.request({
    url:base+'/api/'+path, method, data, timeout:8000,
    header:{'X-Pet':'1','content-type':'application/json'},
    success(r){
      if(r.statusCode===200) resolve(r.data)
      else reject((r.data.source||'')+' '+(r.data.error||'代理错误'))
    },
    fail(e){reject(/timeout/i.test(e.errMsg)?'请求超时':'无法连接本地代理')}
  }))
}
function stamp(v){return v?v.slice(0,19).replace('T',' '):'未知'}
const labels={REQUESTED:'发送中',ACCEPTED_SIMULATED:'模拟受理',REJECTED:'已拒绝',EXPIRED:'已过期',FAILED:'失败'}
function event(e){
  return Object.assign({},e,{when:stamp(e.created_at),label:labels[e.status],origin:e.source==='SCHEDULE'?'定时':'手动'})
}
module.exports={call,interval,stamp,event}
