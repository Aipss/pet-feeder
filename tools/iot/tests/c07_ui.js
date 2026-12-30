const assert=require('assert').strict
let page
global.Page=p=>{page=p;p.setData=o=>Object.assign(p.data,o)}
const api=require('../miniprogram/services/api')
assert(api.remotePlans)
assert(!api.event({mode:'LIVE_LOCKED',status:'NO_REPLY'}).label.includes('已送达'))
assert(api.event({mode:'LIVE_LOCKED',status:'DEVICE_LOCKED'}).label.includes('未出粮'))
let step=0
global.wx={request:r=>{
  assert.equal(r.header['X-C07'],'LIVE_LOCKED')
  if(!step++){
    assert(r.url.endsWith('/api/c07/schedules'));assert.equal(r.method,'POST')
    return r.success({statusCode:200,data:{id:1}})
  }
  assert(r.url.endsWith('/api/c07/plans'))
  r.success({statusCode:200,data:{mode:'LIVE_LOCKED',snapshot:{label:'PENDING'},rows:[
    {id:1,time:'12:30',target_g:10,enabled:true,last:{mode:'LIVE_LOCKED',status:'DEVICE_LOCKED'}}
  ]}})
},showToast(){}}
require('../miniprogram/pages/plans')
page.setData({mode:'LIVE_LOCKED'}) // confirmed by plans GET before a write
page.write(null,'POST',{time:'12:30',target_g:10,enabled:true}).then(()=>{
  assert(page.data.syncText.includes('等待设备确认'))
  assert(page.data.rows[0].lastText.includes('设备已响应'))
  console.log('PASS remote schedule save, sync and locked receipt labels')
}).catch(e=>{console.error(e);process.exitCode=1})
