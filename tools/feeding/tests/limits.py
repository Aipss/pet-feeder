import sys
from sim import *
# Extra boundary assertions use a separate process and do not enlarge the experiment denominator.
for g in [5,12.5,20]:
 s=Session('targets');assert s.batch([request(target_g=g)])=='None'
 for i in range(1,200):
    s.t+=5
    if s.status()['phase']=='Settling':s.H=100-g;s.B=3+g
    s.call('step')
    if not s.active:break
 assert s.status()['status']=='COMPLETED' and s.status()['target_error_g']==0
 s.close()
print('PASS targets 5, 12.5, 20 g')
s=Session('malformed')
for r in [request(target_g=float('nan')),request(request_id='-1'),request(valid=1),request(timestamp=40001),request(3,occurrence_id='another'),request(0,presence='ROI'),request(0,exit_epoch=0),{},request(source=1)|{'source':'BAD'}]:
 assert s.batch([r]) in ['Invalid','Expired'] and s.n==0
s.close()
print('PASS 9 malformed, clock, schedule and vision guards')
s=Session('stale_after_stop')
assert s.batch([request()])=='None'
for i in range(1,201):
 s.t+=5
 if s.status()['phase']=='Settling':s.H=88;s.B=15
 s.call('step','stale' if i==92 else 'ok')
 if not s.active:break
assert s.row['reason']=='WeightInvalid' and s.n==1 and s.row['weight_confirmed']==0
s.close()
print('PASS stale immediately before top-up')
