const assert=require('assert').strict
let page,last,mode='STAGING',toast
global.Page=p=>{page=p;p.setData=v=>Object.assign(p.data,v)}
global.wx={showToast:r=>{toast=r.title}, request:r=>{
  if (r.url.endsWith('status')) return r.success({statusCode:200,data:{source:mode,cloud_dispatch:false}})
  if(r.method!=='GET')last=r.header['X-C07']
  r.success({statusCode:200,data:{mode,cloud_dispatch:mode!=='STAGING',snapshot:{label:'SYNCED'},rows:[]}})
}}
require('../miniprogram/pages/home')
const home=page
require('../miniprogram/pages/plans')
const api=require('../miniprogram/services/api')
;(async()=>{
  await home.refresh()
  assert(home.data.s.sourceLabel.includes('预部署'))
  await page.load()
  assert(page.data.syncText.includes('尚未同步'))
  assert(!page.data.syncText.includes('已确认'))
  await page.write(null,'POST',{time:'12:00',target_g:10,enabled:true})
  assert.equal(last,'STAGING')
  assert(toast.includes('尚未同步'))
  mode='LIVE_LOCKED'
  await page.load()
  assert.equal(page.data.mode,'')
  assert(page.data.error.includes('模式已切换'))
  assert.equal(api.event({mode,status:'NO_REPLY'}).label,'未取得设备回执')
  assert(api.event({mode,status:'DEVICE_LOCKED'}).label.includes('未出粮'))
  console.log('PASS staging labels, mode pinning, receipt distinction')
})().catch(e=>{console.error(e);process.exitCode=1})
