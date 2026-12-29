"""All corruptions use fresh temporary fixture directories."""
from pathlib import Path
import hashlib,subprocess,tempfile,csv
root=Path.cwd()
exe=root/'experiment.ledger'
size,q,qlen,recent,used,flags,version,request=map(int,subprocess.check_output([exe,'layout']).split())
assert qlen==192
print('layout',size,q,qlen,recent,used,flags,version,request)
log=open('evidence/ledger.log','w')
tests=[]
def test(name,outcome):
    tests.append([name,outcome,'PASS'])
    print(name,outcome)

with tempfile.TemporaryDirectory() as tmp:
    def call(d,mode,rc=0):
        cmd=[exe,'bare'] if mode=='bare' else [root/'reg/runner',mode,'123','1','20','original']
        p=subprocess.run(cmd,cwd=d,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=6)
        print(d.name,mode,p.returncode,p.stdout,file=log,flush=True)
        assert p.returncode==rc,p.stdout
        return p.stdout
    def fresh(name):
        d=Path(tmp)/name
        d.mkdir()
        call(d,'init')
        return d
    d=fresh('formal')
    assert 'RESULT COMPLETED' in call(d,'ok')
    file=d/'ledger'
    good=file.read_bytes()
    assert len(good)==size+32 and good[-32:]==hashlib.sha256(good[:-32]).digest()
    assert int.from_bytes(good[q+recent:q+recent+8],'little')==123
    assert 'REPLAY COMPLETED' in call(d,'ok')
    test('completed','replay denied')
    for changed in (False,True):
        target=Path(tmp)/('control'+str(changed))
        target.mkdir()
        raw=bytearray(good[q:q+qlen])
        if changed:raw[recent:recent+8]=bytes(8)
        (target/'bare').write_bytes(raw)
        text=call(target,'bare')
        assert ('SUBMIT' in text)==changed
        test(target.name,'counterexample reproduced' if changed else 'bare duplicate rejected')
    for name,offset in [('recent',q+recent),('used_mg',q+used),('flags',q+flags),('request',request),
                        ('inner_format',q+version),('outer_format',0),('truncation',-1),('digest',size)]:
        bad=bytearray(good)
        if offset<0:bad=bad[:-1]
        elif name=='recent':bad[offset:offset+8]=bytes(8)
        else:bad[offset]^=1
        if 'format' in name:bad[-32:]=hashlib.sha256(bad[:-32]).digest()
        file.write_bytes(bad)
        for op in ('status','ok','ok'):
            logline=call(d,op,70)
            assert 'HOLD' in logline and 'SUBMIT' not in logline and file.read_bytes()==bad
        test(name,'HOLD x3')
    for name in ('fail_reserve','fail_finish','R15','pending_cut'):
        d=fresh(name)
        line=call(d,name,70 if name.startswith('fail') else 75)
        assert line.count('\nSUBMIT ')==(2 if name=='fail_finish' else 0)
        if name=='pending_cut':
            f=d/'ledger'
            raw=f.read_bytes()
            for offset in (q+flags,request):
                bad=bytearray(raw)
                bad[offset]^=1
                f.write_bytes(bad)
                assert 'SUBMIT' not in call(d,'ok',70)
            f.write_bytes(raw)
            test('pending flags and id','HOLD')
        for _ in range(3):
            status=call(d,'status')
            assert 'BLOCK 1' in status and 'ROW 123 INTERRUPTED' in status
            if name!='fail_reserve':assert 'LEDGER 1 123' in status
            assert 'SUBMIT' not in call(d,'ok')
        test(name,'INTERRUPTED x3')
with open('data/simulation/ledger.csv','w',newline='') as f:
    csv.writer(f).writerows([['case','observed','assertion'],*tests])
print('SIMULATION',len(tests),'passed')
