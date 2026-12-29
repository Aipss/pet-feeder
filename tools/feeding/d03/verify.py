"""Run in a new output directory with the two compiled executables."""
import csv
import json
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime
from ingress import Visit, translate, ordered

root = Path.cwd()
tmp = tempfile.TemporaryDirectory()
log = (root/'trace.log').open('w')
recovery, business = [], []
examples = root/'examples'
examples.mkdir()


def save(name, rows):
    with open(name+'.csv','w',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def invoke(folder, mode, args=(1,1,20,'x'), rc=0):
    p=subprocess.run([root/'runner',mode,*map(str,args)],cwd=folder,timeout=120,
                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    print(folder.name,mode,args,'rc',p.returncode,p.stdout,file=log,flush=True)
    assert p.returncode==rc,(mode,p.stdout)
    return p.stdout


def fresh(name):
    d=Path(tmp.name)/name
    d.mkdir()
    invoke(d,'init')
    return d


def counts(out):
    return out.count('\nSUBMIT '),out.count('\nSTART ')


def row(case, point, sub, start, boots, state, initial='commissioned'):
    recovery.append(dict(source='SIMULATION',case=case,initial=initial,injection=point,
                         submissions=sub,pwm_starts=start,restarts=boots,recovered=state,
                         extra_actions=0,duplicate_feed=0,result='PASS'))


def scenario(name,status,n,reason='',gain='',top='',elapsed='',target=20):
    business.append(dict(source='SIMULATION',case=name,state=status,commands=n,reason=reason,
                         target_g=target,bowl_gain_g=gain,hopper_loss_g=gain,
                         target_error_g=round(gain-target,3) if gain!='' else '',
                         residual_g=0 if gain!='' else '',topups=top,ms=elapsed,result='PASS'))


protocol=subprocess.check_output([root/'runner.protocol'],text=True,timeout=5)
print(protocol,file=log)
for line in protocol.splitlines():
    _,case,sub,start=line.split()
    if case.startswith('R'):
        point,state={'R11':('reset','REVIEW_REQUIRED'),'R12':('late ticket','STALE_SESSION'),
                     'R13':('repeat issue before/after eviction','EXPIRED'),
                     'R14':('repeat pending and timed out STOP','STOP_UNKNOWN')}[case]
        row(case,point,sub,start,int(case in ('R11','R12')),state,'ACT06 mock')
    else:
        scenario(case,'ON_TIME' if case=='ACK249' else 'LATE',sub)

for k,point in enumerate(['before receive','created','intent','submitted','ack','pwm start',
                          'pwm end','digital close','weight','completed'],1):
    case=f'R{k:02}'
    d=fresh(case)
    out=invoke(d,case,rc=75 if k<10 else 0)
    n=0 if k<4 else 1 if k<8 else 2
    assert counts(out)==(n,0 if k<6 else n)
    after=invoke(d,'status')
    state='EMPTY' if k==1 else 'COMPLETED' if k==10 else 'INTERRUPTED'
    assert ('ROW ' not in after if k==1 else 'ROW 1 '+state in after)
    if k>1:
        again=invoke(d,'ok')
        assert 'REPLAY '+state in again and counts(again)==(0,0)
        if k<10:
            assert 'BLOCK 1' in after and counts(invoke(d,'ok',(2,1,20,'x'),70))==(0,0)
    row(case,point,*counts(out),1 if k==1 else 2 if k==10 else 3,state)

for case in ['R15','R16','R17','R18','R19','R20']:
    d=fresh(case)
    if case in ('R15','R17','R18'):
        out=invoke(d,'R06' if case=='R18' else case,rc=70 if case=='R17' else 75)
        boots=5 if case=='R18' else 1
        for _ in range(boots):
            after=invoke(d,'status')
            assert 'ROW 1 INTERRUPTED' in after and 'BLOCK 1' in after and counts(after)==(0,0)
        assert counts(out)==((1,1) if case=='R18' else (0,0))
        row(case,dict(R15='short temp file',R17='failed write',R18='repeat restart')[case],
            *counts(out),boots,'INTERRUPTED')
    elif case=='R16':
        f=d/'ledger'
        raw=f.read_bytes()
        import hashlib
        old=b'\x02'+raw[1:-32]
        for bad in (raw[:24],raw[:90]+bytes([raw[90]^1])+raw[91:],old+hashlib.sha256(old).digest()):
            f.write_bytes(bad)
            assert counts(invoke(d,'ok',rc=70))==(0,0)
        row(case,'truncate, bit flip, old schema',0,0,3,'HOLD')
    elif case=='R19':
        out=invoke(d,'cache')
        assert counts(out)==(128,128) and out.count('REPLAY COMPLETED')==8
        for key in (1,33,64):
            again=invoke(d,'ok',(key,1,20,'x'))
            assert counts(again)==(0,0) and 'REPLAY COMPLETED' in again
        row(case,'64 transactions, 128 tickets',128,128,3,'REPLAY')
    else:
        out=invoke(d,'ok')
        for args in ((1,1,19,'x'),(1,2,20,'x'),(1,1,20,'y')):
            after=invoke(d,'ok',args)
            assert 'CONFLICT' in after and counts(after)==(0,0)
        row(case,'target/source/payload mismatch',*counts(out),3,'CONFLICT')
save('RECOVERY_MATRIX',sorted(recovery,key=lambda x:x['case']))

def check(name,expected,n,why=0,gain=None,top=0,args=(1,1,20,'x')):
    d=fresh(name)
    out=invoke(d,name,args)
    assert counts(out)==(n,n) and ' '+expected+' ' in out,(name,out)
    if gain is not None or expected=='UNKNOWN':
        _,state,reason,cmd,attempts,valid,value,residual,ms,used=out.splitlines()[-1].split()
        assert (state,int(reason),int(cmd),int(attempts))==(expected,why,n,top),out
        assert bool(int(valid))==(gain is not None)
        if gain is not None:
            assert abs(float(value)-gain)<.001 and abs(float(residual))<.001
            pairs=[line.split() for line in out.splitlines() if line.startswith('PAIR ')]
            assert abs(float(pairs[-1][-1])-3-gain)<.001 and abs(100-float(pairs[-1][-2])-gain)<.001
        scenario(name,state,n,why,gain if gain is not None else '',top,ms,args[2])
    else:
        assert 'BLOCK 1' in invoke(d,'status')
        scenario(name,expected,n)
    return d,out


for name,n,gain in [('ok',2,20),('minus',3,18),('plus',2,22),('ref',2,19.34),
                    ('transit',2,20),('busy',2,20),('top',5,19.6)]:
    check(name,'COMPLETED',n,0,gain,int(name=='top'))
check('budget','FAILED',9,24,16,3)
check('over','FAILED',2,25,22.5)
for name,why in [('touch',15),('hopper',18),('bowl',18),('unstable',23),
                 ('stale',3),('skew',3),('freeze',3)]:
    check(name,'UNKNOWN',2,why)
check('unknown','STOP_UNKNOWN',1)
check('lost','ACK_TIMEOUT',1)

now=datetime.fromisoformat('2026-12-30T03:00:00+08:00')
for name,target in [('MANUAL',20),('SCHEDULE',12)]:
    plan=name=='SCHEDULE'
    e=dict(mode='SIMULATED',request_id='demo-01',source=name,target_g=target,session_id='test',
           status='ACCEPTED_SIMULATED',created_at=now.isoformat(),expires_at='2026-12-30T03:00:20+08:00',
           schedule_id='plan1' if plan else None,scheduled_at=now.isoformat() if plan else None)
    ids={('plan1','2026-12-29T19:00:00+00:00'):62,'demo-01':61}
    args=translate(e,'test',now,ids)
    d,out=check(name,'COMPLETED',2,0,target,0,args)
    retry=e|dict(request_id='retry',scheduled_at='2026-12-29T19:00:00+00:00') if plan else e
    again=invoke(d,name,translate(retry,'test',now,ids))
    assert counts(again)==(0,0) and 'REPLAY COMPLETED' in again
    for session in ['old']:
        try:translate(e,session,now,ids)
        except ValueError:pass
        else:raise AssertionError()
    states=[x.split()[2] for x in out.splitlines() if x.startswith('STATE ')]
    (examples/(name+'.json')).write_text(json.dumps(dict(input=e,backend='SIMULATION',id=args[0],
        states=states,request_accepted='ACK' in states,execution_completed='ACTION_RESULT' in states,
        physical_stop_confirmed=False,position_confirmed=False,weight_confirmed='WEIGHT' in states,
        final=states[-1],retry='REPLAY'),indent=2))
v=dict(source='SIMULATION',visit_id='fixture-1',valid=True,age_ms=100,presence='PRESENT',
       rule_a_valid=True,rule_a_state='Eating',rule_b_state='Unknown')
visit=Visit(True)
assert not Visit().take(v,False) and visit.take(v,False)
vd,_=check('vision','COMPLETED',2,0,20,0,(2**63+1,0,20,'fixture-1'))
assert 'VISIT_REPLAY' in invoke(vd,'vision',(2**63+2,0,20,'fixture-1'))
damaged=fresh('write_after_start')
assert counts(invoke(damaged,'write_after_start',rc=70))==(1,1)
assert 'ROW 1 INTERRUPTED' in invoke(damaged,'status')
assert counts(invoke(damaged,'ok',(2,1,20,'x'),70))==(0,0)
for state in ['Eating','NotEating','Eating']*20:
    assert not visit.take(v|dict(rule_a_state=state),False)
v2=v|dict(visit_id='busy')
assert not visit.take(v2,True) and not visit.take(v2,False)
assert not visit.take(v|dict(visit_id='B',rule_a_valid=False,rule_b_state='Eating'),False)
assert ordered([dict(request_id='1',source=x) for x in ['SCHEDULE','VISION_AUTO','LOCAL_MANUAL','REMOTE_MANUAL']])[0]['source']=='LOCAL_MANUAL'
(examples/'VIS04.json').write_text(json.dumps(v,indent=2))
save('BUSINESS_SCENARIOS',business)
check('rollback','UNKNOWN',2,3)
d,out=check('retry','COMPLETED',2,0,20)
before=(d/'ledger').read_bytes()
after=invoke(d,'query')
assert 'QUERY COMPLETED 2 1' in after and before==(d/'ledger').read_bytes()
assert counts(invoke(fresh('capacity'),'capacity',rc=70))==(0,0)
fields='request_id action_seq command_id boot_id ticket stop_ticket request_accepted ack execution_completed pwm_finished gpio1_low physical_stop_confirmed position_confirmed weight_confirmed stop state'.split()
def snapshot(line):
    row=dict(zip(fields,line.split()[1:]))
    for key in fields[6:14]:
        row[key]=bool(int(row[key]))
    row['backend']='SIMULATION'
    return row
for mode in ['unknown','top','retry','MANUAL','SCHEDULE','lost']:
    lines=Path(log.name).read_text().splitlines()
    start=next(n for n,x in enumerate(lines) if x.startswith(mode+' '+mode+' '))
    end=next((n for n,x in enumerate(lines[start+1:],start+1) if ' rc ' in x),len(lines))
    stream=[snapshot(x) for x in lines[start:end] if x.startswith('EVIDENCE ')]
    assert stream and not any(x['physical_stop_confirmed'] or x['position_confirmed'] for x in stream)
    (examples/(mode+'-status.json')).write_text(json.dumps(stream,indent=2))
save('BUSINESS_SCENARIOS',business)
print('FINAL SIMULATION PASS',len(recovery),'recovery',len(business),'business/protocol')
