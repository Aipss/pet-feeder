const assert=require('assert').strict, fs=require('fs'), vm=require('vm')
// These fixtures are REPLAY-only. Keep live source validation intact in production.
Object.assign(require('../miniprogram/services/config'),{profile:'D01_HOST',base:'http://127.0.0.1:8766'})
process.chdir('miniprogram')
const config=JSON.parse(fs.readFileSync('app.json'))
let page, pending=[], modal
global.wx={
 request:r=>pending.push(r),showModal:r=>modal=r,
 showToast(){},pageScrollTo(){}
}
global.Page=p=>{page=p;p.setData=x=>Object.assign(p.data,x)}
const pages={}
for(const dir of ['.','services','pages']){
 for(const f of fs.readdirSync(dir)){
  const path=dir+'/'+f
  if(f.endsWith('.json')) JSON.parse(fs.readFileSync(path))
  if(f.endsWith('.js')) new vm.Script(fs.readFileSync(path,'utf8'),{filename:path})
 }
}
for(const name of config.pages){
 for(const ext of ['js','json','wxss','wxml'])assert(fs.existsSync(name+'.'+ext))
 require('../miniprogram/'+name)
 pages[name.split('/')[1]]=page
 for(const m of fs.readFileSync(name+'.wxml','utf8').matchAll(/bind\w+="(\w+)"/g))assert.equal(typeof page[m[1]],'function')
}
function reply(path,data,method='GET'){
 const r=pending.shift()
 assert(r.url.endsWith('/api/'+path))
 assert.equal(r.method,method)
 r.success({statusCode:200,data})
 return r.data
}
const wait=()=>new Promise(r=>setImmediate(r))
async function main(){
 const {home,feed,plans,history}=pages
 home.onShow();home.refresh();assert.equal(pending.length,1)
 reply('status',{source:'REPLAY',stale:true,boot_ms:12002,frame:20,pet_present:false,bowl_weight_g:0})
 home.onHide()
 await wait()
 assert.equal(home.data.s.hopper,'—');assert.equal(home.data.s.bowl,0)
 assert.equal(home.data.s.presence,'未在场');assert.equal(home.data.s.behavior,'未知')
 home.onShow();pending.shift().fail({errMsg:'timeout'});home.onHide();await wait()
 assert.equal(home.data.s,null)
 feed.submit();modal.success({confirm:true});feed.submit();assert.equal(pending.length,1)
 const ev={status:'ACCEPTED_SIMULATED',mode:'SIMULATED',target_g:20,source:'MANUAL',created_at:'2026-12-29T08:00:00+08:00',reason:'受理'}
 const body=reply('feed',ev,'POST')
 assert(body.request_id&&body.target_g===20&&body.mode==='SIMULATED')
 await wait();reply('events',[ev]);await wait()
 assert.equal(feed.data.rows[0].label,'模拟受理')
 feed.submit();modal.success({confirm:true});pending.shift().fail({errMsg:'timeout'})
 await wait();reply('events',[]);await wait();assert(feed.data.msg.includes('超时'))
 plans.save()
 const p=reply('schedules',{id:1},'POST');assert.equal(p.enabled,false)
 await wait();reply('schedules',[{...p,id:1}]);await wait()
 const e={currentTarget:{dataset:{index:0}},detail:{value:true}}
 plans.toggle(e);assert(reply('schedules/1',{},'PUT').enabled)
 await wait();reply('schedules',[]);await wait()
 history.onShow();reply('history',{events:[ev,{...ev,status:'REJECTED'}],days:['2026-12-29'],photos:[]})
 await wait();assert.equal(history.data.days[0].g,20)
 assert.equal(pending.length,0)
 console.log('PASS JSON / routes / JS syntax / bindings / wx.request / polling / timeout / confirmation / plans / history')
}
main().catch(e=>{console.error(e);process.exitCode=1})
