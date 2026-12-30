"""Local C++ stdin harness ONLY. Run from tools/iot via python -m int03.cross PATH."""
from backend.c07 import RemotePlans,checked
from backend.store import CN
from datetime import datetime,timedelta
from pathlib import Path
import json,subprocess,sys,tempfile

with tempfile.TemporaryDirectory() as tmp, subprocess.Popen(
        [sys.argv[1]],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
    t=datetime(2026,12,31,7,59,59,tzinfo=CN)
    seen=[]
    def call(p):
        seen.append(p)
        frame=dict(id='10001',version='1.0',params=p)
        print(int(t.timestamp()),json.dumps(frame),file=proc.stdin,flush=True)
        ack=json.loads(proc.stdout.readline())
        if not ack:return {}
        assert ack['id']==frame['id'] and ack['code']==200
        return dict(code=0,data=ack['data'])  # emulate HTTP envelope only
    s=RemotePlans(Path(tmp)/'store.db','host',lambda:t,call)
    s.change(dict(time='08:00',target_g=12,enabled=True))
    assert s.sync()=='SYNCED'
    before=seen[-1]
    assert before['next_utc']==int(t.timestamp())+1
    t+=timedelta(seconds=1)
    s.tick()
    assert s.send_one()
    current=seen[-1]
    assert current['next_utc']==before['next_utc']+86400
    assert s.events()[0]['status']=='DEVICE_LOCKED'
    assert checked(call,current)=='ACTUATOR_LOCKED'
    assert call(before)=={}
    assert call(dict(current,target_g=21))=={}
    assert call(dict(current,kind='FEED'))=={}
    assert call(dict(current,expires_utc=int(t.timestamp())))=={}
    assert call(dict(current,next_utc=0))=={}
    s.change(None,1,True)
    assert s.sync()=='SYNCED' and seen[-1]['next_utc']==0
    probe=dict(seen[-1],kind='PROBE',rev=0)
    assert checked(call,probe)=='PROBE_LOCKED'
    proc.stdin.close()
    s.db.close()
    print('PASS host SYNC / DUE / duplicate / rejection / CLEAR / PROBE')
