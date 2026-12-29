"""Finite fixture runner. Only executable backend is the local C++ memory model."""
from pathlib import Path
import subprocess,json,csv,math
out=Path('data/simulation')
sources=['VISION_AUTO','LOCAL_MANUAL','REMOTE_MANUAL','SCHEDULE']
priority=[1,2,3,0]
def request(source=1,id=41,**extra):
 r=dict(schema_version='D01/1',source=sources[source],session_id='sim1',request_id=str(id),timestamp=40000,target_g=20,valid=True,units='g')
 if source==0:r.update(presence='Present',exit_epoch=1)
 if source==3:r.update(occurrence_id=str(id))
 return r|extra
def dump(p,obj):Path(p).write_text(json.dumps(obj,indent=2,ensure_ascii=False))
def save(p,rows):
 with open(p,'w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
trace=[];decisions=[];results=[]
class Session:
 def __init__(self,name):
    self.name=name;self.p=subprocess.Popen(['build/session'],stdin=-1,stdout=-1,text=True)
    self.seen=set();self.t=40000;self.H=100;self.B=3;self.src='-';self.active=0;self.n=0;self.session='sim1';self.target=20
 def call(self,op,mode='ok',src=1,id=1,age=0,target=20):
    print(op,self.t,src,id,age,target,self.H,self.B,mode,file=self.p.stdin,flush=True)
    reason,phase,*v=self.p.stdout.readline().split()
    self.n,stop,verified,self.active,unknown,locked,job,fp,executed=map(int,v)
    status='UNKNOWN' if unknown else 'RUNNING' if self.active else 'COMPLETED' if verified and stop else 'FAILED' if locked or op=='step' else 'IDLE'
    if op=='reset':stop=verified=0;phase='Restart'
    loss=round(100-self.H,3);gain=round(self.B-3,3)
    self.row=dict(case=self.name,ms=self.t-40000,source=self.src,job=str(job),status=status,phase=phase,feeding=['Disabled','Idle','Reserving','Dispensing','Accounting','Cooldown','Recovery'][fp],actions=self.n,forward_executed=executed,stop_confirmed=stop,weight_confirmed=verified,locked=locked,H=self.H,B=self.B,hopper_loss_g=loss,bowl_gain_g=gain,target_error_g=round(gain-self.target,3),abs_error_g=round(abs(gain-self.target),3),balance_residual_g=round(loss-gain,3),input=mode,reason=reason)
    trace.append(self.row.copy());return reason
 def status(self):return self.row.copy() if hasattr(self,"row") else dict(status="IDLE")
 def batch(self,requests,mode='ok'):
    winner=False
    for r in sorted(requests,key=lambda r:(priority.index(sources.index(r['source'])) if r.get('source') in sources else 9,str(r.get('request_id')))):
        before=self.n;key=r.get('request_id');source=r.get('source')
        reason='Invalid'
        try:
            src=sources.index(source);target=r['target_g'];stamp=r['timestamp']
            if not (r['schema_version']=='D01/1' and r['valid'] is True and r['units']=='g' and
             isinstance(key,str) and key==str(int(key)) and 0<int(key)<2**63 and type(stamp)==int and
             type(target) in (int,float) and 5<=target<=20 and (src!=3 or r['occurrence_id']==key) and
             (src!=0 or (target==20 and r['presence']=='Present' and r['exit_epoch']==1))):raise ValueError()
            if self.session!=r['session_id']:reason='Session'
            elif not 0<=self.t-stamp<30000:reason='Expired'
            elif key in self.seen:reason='Duplicate'
            elif winner:reason='Conflict'
            else:
                self.seen.add(key)
                if not self.active:self.src=source;self.target=target
                reason=self.call('ask',mode,src,int(key),self.t-stamp,target)
                winner=reason=='None'
            if reason=='Conflict':self.seen.add(key)
        except (KeyError,ValueError,TypeError,OverflowError):pass
        decisions.append(dict(case=self.name,ms=self.t-40000,source=source,request_id=key,received=True,status='ACCEPTED' if reason=='None' else 'REJECTED',reason=reason,actions_before=before,actions_after=self.n))
    return decisions[-1]['reason']
 def close(self):
    self.p.stdin.close();assert self.p.wait(timeout=2)==0
# Prescribed cumulative mass after each simulated cycle. No fitted flow model.
cases={
 'normal':([16,19.6],'Target',2),'exact':([20],'Target',1),'slight':([19.34],'Target',1),
 'under':([8,8],'NoFlow',2),'excess':([23],'OverTarget',1),'lost':([(12,0)],'Imbalance',1),
 'added':([(0,12)],'Imbalance',1),'touchB':([20],'OverTarget',1),'touchH':([20],'Imbalance',1),
 'mismatch':([(16,10)],'Imbalance',1),'invalid':([12],'WeightInvalid',1),'stale':([12],'WeightInvalid',1),
 'future':([12],'WeightInvalid',1),'skew':([12],'WeightInvalid',1),'rollback':([12],'InvalidTime',1),
 'unstable':([12],'SettleTimeout',1),'noack':([12],'ServoFault',0),'unknown':([12],'CloseFailed',1),
 'midLatch':([12],'ServoFault',1),'reset':([12],'Restart',1),'late':([12],'TransactionTimeout',1),
 'silent':([12],'Timeout',0),'limit':([2,4,6,8],'OpenBudget',3),
 'lowOut':([17.99,17.99],'NoFlow',2),'lowEdge':([18],'Target',1),'lowIn':([18.01],'Target',1),
 'highIn':([21.99],'Target',1),'highEdge':([22],'Target',1),'highOut':([22.01],'OverTarget',1),
 'remote':([20],'Target',1),'conflict':([20],'Target',1),'vision':([20],'Target',1),'schedule':([20],'Target',1)}
def check(label,got,want):
 if got!=want:raise AssertionError((label,got,want))
 print('PASS',label,got)
def run(name,loads,end,count):
 s=Session(name);src={'remote':2,'vision':0,'schedule':3}.get(name,1);r=request(src)
 if name=='conflict':
    s.batch([request(j,41+j) for j in [0,3,2,1]])
    check('order',[x['reason'] for x in decisions[-4:]],['None']+['Conflict']*3)
 else:check(name+' accept',s.batch([r]),'None')
 if name in ('remote','vision','schedule'):
    check(name+' retry',s.batch([r]),'Duplicate')
    check(name+' busy',s.batch([request(src,42)]),'Busy')
 phase='';mode='ok'
 for k in range(1,5001):
    s.t+=5;mode='ok'
    if name in ('silent','noack'):mode=name
    if name=='late' and k==2:s.t+=30
    if name=='reset' and k==10:
        reason=s.call('reset');break
    if name=='unknown' and k>6:mode='unknown'
    if phase=='Settling':
        load=loads[min(s.n,len(loads))-1]
        loss,gain=load if isinstance(load,tuple) else (load,load)
        s.H=round(100-loss,2);s.B=round(3+gain,2)
        if name in ('invalid','stale','future','skew','rollback','unstable'):mode=name
        if name=='midLatch':mode='latch'
        if name=='touchB':s.B=40;mode='unstable'
        if name=='touchH':s.H=110;mode='unstable'
    reason=s.call('step',mode);phase=s.row['phase']
    if not s.active:break
 final=s.status()
 check(name,(reason,s.n,s.active,final['weight_confirmed']),(end,count,0,int(end=='Target')))
 if end=='Target':assert final['stop_confirmed'] and abs(final['target_error_g'])<=2
 if name in ('unknown','reset','silent'):assert final['status']=='UNKNOWN'
 if name in ('reset','schedule','remote','unknown'):
    if name!='unknown':s.call('reset');s.session='sim2';s.seen.clear()
    check(name+' old',s.batch([r]),'Duplicate' if name=='unknown' else 'Session')
    check(name+' replay',s.batch([r|dict(session_id=s.session)]),'Duplicate')
    check(name+' fresh',s.batch([request(1,99,session_id=s.session)]),'Recovery' if name=='reset' else 'Uncertain' if name=='unknown' else 'Cooldown')
    assert s.n==count and not s.active
 results.append(final);s.close()
if __name__=='__main__':
 dump('fixtures/cases.json',cases)
 for j,label in enumerate(sources):dump('fixtures/'+label+'.json',request(j))
 for name,args in cases.items():run(name,*args)
 for mode,expected,r in [('invalid','Weight',{}),('stale','Weight',{}),('skew','Weight',{}),('missing','Servo',{}),('latch','Dispense',{}),('expired','Expired',dict(timestamp=10000)),('large','Invalid',dict(target_g=21)),('zero','Invalid',dict(target_g=0)),('units','Invalid',dict(units='kg')),('bad','Invalid',dict(valid=False))]:
    s=Session('deny_'+mode);check('deny_'+mode,s.batch([request(**r)],mode),expected)
    assert not s.active and not s.n;s.close()
 save(out/'trace.csv',trace);save(out/'requests.csv',decisions);save(out/'results.csv',results)
 for n in ('normal','remote','vision','schedule','unknown','conflict'):
    dump('examples/'+n+'.json',dict(schema_version='D01/1',backend='SIMULATION',decisions=[d for d in decisions if d['case']==n],result=next(x for x in results if x['case']==n)))
