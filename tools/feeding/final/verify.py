import csv,math,sys,subprocess,tempfile,statistics as st
from pathlib import Path
from itertools import product
root=Path.cwd()
raw=(root/'data/derived/input.txt').read_bytes()
out=root/'data/simulation'
log=open('evidence/final.log','w')
cases=[]
def call(folder,*args,base=False,code=0):
    p=subprocess.run([root/('reg/runner' if base else 'experiment'),*map(str,args)],cwd=folder,
                     input=raw,capture_output=True,timeout=10)
    text=p.stdout.decode()+p.stderr.decode()
    print(args,p.returncode,text,file=log,flush=True)
    assert p.returncode==code,(args,text[-450:])
    return text

with tempfile.TemporaryDirectory() as tmp:
    def fresh(name):
        d=Path(tmp)/name
        d.mkdir()
        return d
    def record(name,kind,obs):
        cases.append(dict(test=name,source=kind,observation=obs,status='PASS'))
    for name in ['observe','low','paired','synthetic','unknown','rollback']:
        d=fresh(name)
        text=call(d,name)
        if name=='observe':
            (out/'observer.csv').write_bytes((d/'observer.csv').read_bytes())
        record(name,{'paired':'FIELD_WEIGHT + SYNTHETIC_PRESENCE','low':'FIELD_WEIGHT + SYNTHETIC_PRESENCE','observe':'OFFLINE REPLAY'}.get(name,'SIMULATION'),text.splitlines()[-1])
        if name in ('low','unknown'):
            test='reboot' if name=='low' else 'unresolved'
            assert 'SUBMIT' not in call(d,test)
            record(test,'SIMULATION','no action')
    for test,args in [('time',[299,300,2999,3000,3001]),('trial',range(5)),('edge',[4.99,5,5.01])]:
        for a in args:
            text=call(fresh(test+str(a)),test,a)
            record(test+str(a+1 if test=='trial' else a),'HYBRID SIMULATION' if test=='trial' else 'SIMULATION',text.splitlines()[-1])
    for name,expected in [('pending_cut','INTERRUPTED'),('lost','INTERRUPTED'),('unknown','STOP_UNKNOWN')]:
        d=fresh('disk'+name)
        def run(op,rc=0):
            return call(d,op,1,1,20,'x',base=True,code=rc)
        run('init')
        text=run(name,75 if name=='pending_cut' else 0)
        if name=='pending_cut':assert 'SUBMIT' not in text
        else:assert ('STOP_DIGITAL' if name=='lost' else 'STOP_UNKNOWN') in text
        for k in range(3):
            state=run('status')
            assert 'ROW 1 '+expected in state and 'BLOCK 1' in state and 'SUBMIT' not in state
        assert 'REPLAY '+expected in run('ok')
        record('disk_'+name,'SIMULATION',expected)
    rows=[]
    for m,target,start in product(range(3),(18,20,22),range(16)):
        text=call(fresh(f'{m}-{target}-{start}'),'model',m,start,target)
        row=text.splitlines()[-1].split(',')
        assert row[0]=='MODEL'
        rows.append([float(x) for x in row[1:]])
def save(name,fields,rows):
    with (out/name).open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(fields)
        w.writerows(rows)
save('extra.csv',cases[0].keys(),[x.values() for x in cases])
save('runs.csv','model offset target outcome reason valid error residual settle_ms topups commands'.split(),rows)
stats=[]
for model,target in product(range(3),(18,20,22)):
    group=[r for r in rows if r[0]==model and r[2]==target]
    valid=[r for r in group if r[5]]
    errors=[x[6] for x in valid]
    e=sorted(map(abs,errors))
    ok=sum(r[3]==1 for r in group)
    stats.append([model,target,len(group),len(valid),ok,len(group)-ok,st.mean(errors),st.mean(e),e[math.ceil(.95*len(e))-1],
        max(e),st.mean(abs(x[7]) for x in valid),st.mean(x[8] for x in valid),
        sum(x[4] in (22,23) for x in group),sum(x[9] for x in group)])
save('models.csv','model target runs valid success abnormal mean_error mae p95 maximum residual_mae settle_ms timeouts topups'.split(),stats)
print('extra',len(cases),'model runs',len(rows))
