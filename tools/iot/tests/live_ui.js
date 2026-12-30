// Exercise the actual page methods in Node. No network or WeChat runtime.
const assert=require('assert').strict
const config=require('../miniprogram/services/config')
assert.equal(config.profile,'ONENET_LIVE')
assert.equal(config.base,'http://127.0.0.1:8768') // C07 default, legacy LIVE fixture below
config.profile='ONENET_LIVE'
config.base='http://127.0.0.1:8767'
let page,req
global.Page=p=>{page=p;p.setData=x=>Object.assign(p.data,x)}
global.wx={request:r=>{req=r}}
require('../miniprogram/pages/home')
const home=page
async function send(data,statusCode=200){
  const done=home.refresh()
  assert.equal(req.url,config.base+'/api/status')
  req.success({statusCode,data})
  await done
  return home.data.s
}
async function main(){
  const timestamp='2026-12-30T02:00:00+08:00'
  const sample={source:'LIVE',connection:'UNKNOWN',timestamp,stale:true,
    reported_at:{bowl_weight_g:timestamp,hopper_weight_g:timestamp,temperature_c:timestamp,pet_present:timestamp},
    valid:{hopper_weight_g:false,bowl_weight_g:true},field_stale:{temperature_c:true,pet_present:false},
    bowl_weight_g:0,hopper_weight_g:23,temperature_c:19.5,pet_present:true,eating:'UNKNOWN'}
  const s=await send(sample)
  assert.deepEqual([s.hopper,s.bowl,s.temp,s.humidity,s.presence,s.behavior,s.link],
                   ['—',0,19.5,'—','在场','未知','在线状态未知'])
  const old=await send({...sample,reported_flags:{pet_present:false,fault_active:false,vision_valid:true},
    pet_present:false,fault_active:false,field_stale:{pet_present:true,fault_active:true,vision_valid:true}})
  assert.equal(old.presence,'未知')
  assert.equal(old.fault,'未知')
  assert.deepEqual(old.properties.map(x=>x.label),['历史有效','历史未检测到','历史未报告故障'])
  assert.equal(s.reports.find(x=>x.key==='temperature_c').state,'过期')
  assert.equal(s.reports.find(x=>x.key==='humidity_rh').state,'无上报')
  assert.equal((await send({...sample,connection:'OFFLINE'})).link,'离线')
  for(const [error_code,msg] of [['EXPIRED','过期'],['FORBIDDEN','权限'],['OFFLINE','离线'],['SERVICE','查询失败']]){
    assert.equal(await send({source:'LIVE',error_code,error:'查询失败'},502),null)
    assert(home.data.error.includes(msg))
  }
  assert.equal(await send({source:'MOCK'}),null)
  assert.equal((await send(sample)).source,'LIVE')
  config.profile='D01_HOST'
  require('../miniprogram/pages/feed')
  page.setData({id:'old',receipt:{},msg:'old'})
  page.input({detail:{value:'12'}})
  assert.deepEqual([page.data.id,page.data.msg,page.data.receipt],['','',null])
  const api=require('../miniprogram/services/api')
  assert.equal(api.grams('23'),null)
  require('../miniprogram/pages/history')
  const done=page.onShow()
  req.success({statusCode:200,data:{events:[{mode:'SIMULATED',status:'ACCEPTED_SIMULATED',target_g:20,created_at:timestamp}],
     days:['2026-12-29','2026-12-30','2026-12-31'],photos:[]}})
  await done
  assert(page.data.days[1].line.includes('rotate(-'))
  assert(!page.data.days[2].line.includes('rotate(-'))
  console.log('PASS LIVE validity, stale, missing, presence, offline, auth errors, no fallback, recovery, edit reset, chart slopes')
}
main().catch(err=>{console.error(err);process.exitCode=1})
