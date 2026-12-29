"""Optional local checks using reviewed VIS04 examples and the pinned C in-memory store."""
import json
import sys
import hashlib
import runpy
import tempfile
import subprocess
from pathlib import Path
from datetime import datetime
from ingress import Visit, translate, from_vis04

def run(args):
    with tempfile.TemporaryDirectory() as d:
        def call(mode):
            return subprocess.check_output([Path.cwd()/'runner',mode,*map(str,args)],cwd=d,text=True,timeout=10)
        call('init')
        out=call('ok')
        assert 'RESULT COMPLETED' in out
        repeat=call('ok')
        assert 'REPLAY COMPLETED' in repeat and 'SUBMIT' not in repeat
        print('SIMULATION',args[:3],out.splitlines()[-1],repeat.splitlines()[-1])

session=Visit(True)
for line in Path(sys.argv[1]).read_text().splitlines():
    row=json.loads(line)
    event=from_vis04(row,'visit1')
    take=Visit(True).take(event,False)
    print('SIMULATION VIS04',row['case'],take)
    assert take==(row['case'] in ('empty','below','recovered'))
    if session.take(event,False):
        run((2**63+1,0,20,'visit1'))
assert session.seen=={'visit1'}
assert hashlib.sha256(Path(sys.argv[2]).read_bytes()).hexdigest()=='965fbb43926a7a42beafc0f28798eb75b2016b2e03194be71400e9e5b0142bbf'
Store=runpy.run_path(sys.argv[2])['Store']
now=datetime.fromisoformat('2026-12-30T03:00:00+08:00')
c=Store(':memory:',clock=lambda:now)
c.session='fixture'
c.feed(dict(mode='SIMULATED',request_id='manual',target_g=20,expires_at='2026-12-30T03:01:00+08:00'))
c.change(dict(time='03:00',enabled=True,target_g=12))
c.tick()
c.tick()
events=c.events()
assert len(events)==2
for e in events:
    args=translate(e,c.session,now,{'manual':101,(1,'2026-12-29T19:00:00+00:00'):102})
    run(args)
    Path('examples/C_'+e['source']+'.json').write_text(json.dumps(e,indent=2,ensure_ascii=False))
