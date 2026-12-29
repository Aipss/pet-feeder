"""Offline only. Exercise the pinned C backend and page in a disposable directory."""
from datetime import datetime, timezone
from pathlib import Path
import json, subprocess, sys, tempfile
from unittest.mock import patch
from types import SimpleNamespace
from presence_test import root, here, examples

c_commit='d7bbec5e0958ed9a1be92bbd0f1dae58b73e1569'
page=r"""
const input=JSON.parse(require('fs').readFileSync(0,'utf8'))
let home,request
global.Page=p=>{home=p;p.setData=x=>Object.assign(p.data,x)}
global.wx={request:r=>{request=r}}
require('./miniprogram/pages/home')
async function display(){
  const results=[]
  for(const data of input){
    const response=home.refresh()
    request.success({statusCode:200,data})
    await response
    const s=home.data.s
    results.push([s.presence,s.properties.find(p=>p.key==='pet_present')?.label])
  }
  console.log(JSON.stringify(results))
}
display()
"""
with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp)
    site=work/'tools/iot'
    bundle=subprocess.check_output(['git','archive',c_commit,'tools/iot'],cwd=root,timeout=10)
    subprocess.run(['tar','-x'],cwd=work,input=bundle,check=True,timeout=10)
    sys.path.insert(0,str(site))
    from backend import data
    store=SimpleNamespace(session='SYNTHETIC',fault=False)
    cases=[]
    for i,(state,previous,age) in enumerate([(0,None,0),(1,None,0),(2,None,0),
                                             (0,2,0),(0,1,0),(2,None,31000),(1,None,0)]):
        # Emulate latest-property retention. A missing pet_present does not delete its old value.
        now=1800000100000+i*40000
        rows=[dict(identifier=k,time=now-age,value=examples[state][k]['value'])
              for k in ('vision_valid','pet_present') if k in examples[state]]
        if previous is not None:
            rows.append(dict(identifier='pet_present',time=now-500,value=examples[previous]['pet_present']['value']))
        with patch.object(data,'query',return_value=rows),patch.object(data,'now',return_value=datetime.fromtimestamp(now/1000,timezone.utc)):
            cases.append(data.status('LIVE',store))
    def display():
        return json.loads(subprocess.check_output(['node','-e',page],cwd=site,
            input=json.dumps(cases).encode(),timeout=10))
    before=display()
    assert before[3:5]==[['未知','检测到'],['未知','未检测到']]
    print('C original reproduced unmarked cached details',before[3:5])
    subprocess.run(['git','apply',here/'presence-live.patch'],cwd=work,check=True,timeout=10)
    after=display()
    assert after==[['未知',None],['未在场','未检测到'],['在场','检测到'],
                   ['未知','历史检测到'],['未知','历史未检测到'],['未知','历史检测到'],['未在场','未检测到']]
    print('C patch PASS 7 LIVE cases',after,flush=True)
    subprocess.run(['node','tests/live_ui.js'],cwd=site,check=True,timeout=15)
