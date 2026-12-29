"""Explicit offline adapter. Each request is a separate D01 scenario."""
import json, os
from pathlib import Path
import subprocess
import sys

class Host:
    def __init__(self,root,scenario='ok'):
        self.root=Path(root).resolve()
        self.scenario=scenario
        if not all((self.root/f).is_file() for f in
                   ('scripts/sim.py','scripts/bridge.py','build/session')):
            raise ValueError('D01 host fixture not installed')

    def run(self, event, number):
        from .store import grams
        if event.get('mode')!='SIMULATED' or not grams(event.get('target_g')):
            raise ValueError
        proc=subprocess.run([sys.executable,'-IB',str(Path(__file__).resolve()),'worker'],
            cwd=self.root,env={k:v for k,v in os.environ.items() if k in ("PATH","SystemRoot","LANG")},timeout=4,input=json.dumps([event,number,self.scenario]),
            capture_output=True,text=True,check=True)
        return json.loads(proc.stdout)

def worker():
    # Trusted D01 simulation directory only. No proxy credentials in process input.
    sys.path.insert(0,str(Path('scripts').resolve()))
    from datetime import datetime
    import bridge,sim
    e,num,scenario=json.load(sys.stdin)
    s=sim.Session('C02L')
    try:
        key=e['request_id'] if e['source']=='MANUAL' else (e['schedule_id'],e['scheduled_at'])
        r=bridge.from_c(e,datetime.fromisoformat(e['created_at']),s.t,e['session_id'],{key:num})
        r['session_id']=s.session
        if scenario=='expired':
            r['timestamp']=s.t-30000
        reason=s.batch([r],scenario if scenario in ('invalid','missing','latch') else 'ok')
        out=dict(source='D01_HOST_SIMULATION',request=r,decision=sim.decisions[-1]['status'],
                 reason=reason,case_id=e['session_id']+'-'+str(num))
        if reason=='None':
            out['repeat']=s.batch([r])
            for _ in range(5000):
                s.t+=5
                settling=s.status().get('phase')=='Settling'
                if settling:
                    s.H=100-r['target_g']
                    s.B=3+r['target_g']
                mode='unstable' if settling and scenario=='unstable' else (
                    'noack' if scenario=='noack' else 'ok')
                s.call('step',mode)
                if not s.active:
                    break
            row=s.status()
            out['result']={k:row[k] for k in ('status','reason','job','locked','stop_confirmed',
                'weight_confirmed','bowl_gain_g','hopper_loss_g','actions')}
        print(json.dumps(out))
    finally:
        s.close()

if __name__=='__main__' and sys.argv[1:]==['worker']:
    worker()
