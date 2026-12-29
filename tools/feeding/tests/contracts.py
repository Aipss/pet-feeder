"""Optional local contract test. Trusted fixtures and C simulator only."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from datetime import datetime,timedelta

c,host,vis,status=map(Path,sys.argv[1:])
sys.path.insert(0,str(c.resolve()))
from backend.d01 import Host
from backend.store import Store,CN

with zipfile.ZipFile(status) as f:
    a=json.loads(f.read('request.json'))['status']
assert a['rev']==400 and a['profile']==3 and a['rail']=='UNKNOWN'
print('A: rev400 profile3, rail unknown, no stopping proof, no action')
events=[json.loads(s) for s in vis.read_text().splitlines()]
for x in events:
    assert x['schema_version']=='VIS02.offline.1' and x['source']=='SYNTHETIC_SCENARIO'
    assert x['rule_a_state'] in ('EATING','NOT_EATING','UNKNOWN')
    assert not {'request_id','target_g','command'} & x.keys()
print('B: display only',len(events),'synthetic events, no requests')
now=datetime(2026,12,30,8,0,tzinfo=CN)
with tempfile.TemporaryDirectory() as d:
    def open_db():
        s=Store(Path(d)/'audit.db',clock=lambda:now)
        s.host=Host(host)
        return s
    s=open_db()
    p=dict(request_id='fixture-manual',target_g=20,mode='SIMULATED',
           expires_at=(now+timedelta(seconds=20)).isoformat())
    first=s.feed(p)
    assert first['d01']['result']['status']=='COMPLETED'
    assert first['d01']['repeat']=='Duplicate' and s.feed(p)==first
    s.change(dict(time='08:00',target_g=12,enabled=True))
    s.tick();s.tick()
    s.db.close()
    s=open_db()
    s.tick()
    assert s.feed(p)==first and len(s.events())==2
    scheduled=next(e for e in s.events() if e['source']=='SCHEDULE')
    assert scheduled['d01']['result']['bowl_gain_g']==12
    assert scheduled['d01']['repeat']=='Duplicate'
    assert s.db.execute('select count(*) from d01_ids').fetchone()[0]==2
    s.host=Host(host,'unstable')
    x=s.feed(p|dict(request_id='fixture-unknown'))
    assert x['status']=='FAILED' and x['d01']['result']['status']=='UNKNOWN'
    assert x['d01']['result']['actions']==1
    s.db.close()
print('C: manual retry, plan duplicate, database reopen, unknown without top-up PASS')
