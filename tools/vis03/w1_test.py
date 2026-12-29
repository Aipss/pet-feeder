"""Use the approved W1 recorder offline with generated data. No installer or serial import."""
import os,sys,io,zipfile,tempfile,contextlib,json
from pathlib import Path
import analyze_w1 as w
sys.path.insert(0,str(Path(os.environ['U'])/'tools/d02'))
import field,export_w1
def events():
    yield from field.simulated()
    t,k,line=list(field.simulated())[-1]
    yield t+.01,'key','d'
    for i in range(116):
        ms=int(t*1000)+10000+400*(i+1)
        b=60-.4*i
        yield t+(i+1)*.4,'bytes',f'@D1 {ms} 79000 100000 0 0 0 {ms//400} 1 2 1 0 {ms-300} 305123 0.88 140 1 1 1 7 {ms-50} -537333 {b:.2f} 1 1 1 12 {ms-60} 455000 23.42 55 1 {ms-100} 24.31 56 1 {ms-120} #\n'.encode()
    yield t+47,'rx',f'@J {ms//400} 0 4 ffd8ffd9\n'.encode()
def reject(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('invalid input accepted')
def test(p,oracle):
    folder=p/'records'/'FIELD_SYNTHETIC_ONLY'
    with contextlib.redirect_stdout(io.StringIO()):
        field.run(events(),folder,'FIELD')
        export_w1.bundle(folder)
    bundle=folder.with_suffix('.zip')
    x=w.analyze(bundle,p/'模拟 结果',True,oracle,fixture=True)
    y=w.analyze(folder,p/'dir',True,oracle,fixture=True)
    assert x==y and x['indexed']==x['raw_jpeg']==1 and x['source']=='SYNTHETIC'
    assert x['epochs'][0]['model_ms']['mean']==305.123
    assert len(x['transfers'])==5 and x['stages'][-1]['phase']=='decrease'
    assert x['stages'][-1]['windows_ge2'] and x['stages'][0]['negative_ratio']>0
    print('PASS W1 recorder/export, ZIP, directory, unit, JPEG, 5 transfers, decrease, C++',x['cpp_compared'])
    d,s=w.load(bundle)
    tele=json.loads(d['telemetry.jsonl'].splitlines()[0])
    tele['infer']=.305123
    d['telemetry.jsonl']=json.dumps(tele).encode()+b'\n'+d['telemetry.jsonl'].split(b'\n',1)[1]
    reject(lambda:w.normalize(d,s))
    with zipfile.ZipFile(bundle,'a') as z:z.writestr('../unsafe','test')
    reject(lambda:w.load(bundle))
    (folder/'events.jsonl').write_text('tamper')
    reject(lambda:w.load(folder))
    print('PASS reject D1 mismatch, path traversal, hash mismatch')
    def sample(ms,f,g,age,hv=1):
        return f'@D1 {ms} 79000 100000 0 0 0 {f} 1 2 1 0 {ms-300} 245123 0.88 140 {hv} 1 1 7 {ms-50} -537333 {g} 1 1 1 12 {ms-age} 455000 23.42 55 1 {ms-100} 24.31 56 1 {ms-120} #\n'.encode()
    raw=b''.join([sample(1000,1,5,60),sample(1400,1,2,50),sample(2200,2,3,750),
                  sample(3000,3,3,-1),sample(3500,4,4.99,60,0),sample(500,1,2,60)])
    _,r,_,_,_,_=w.normalize({'raw.bin':raw},{})
    assert [z['reason4'] for z in r]==['DISPLAY_5_UNCERTAIN','REPEATED_FRAME','BOWL_TIME','BOWL_TIME','','HOLD']
    assert w.replay(r,True,oracle)==5 and r[4]['a']==2
    print('PASS 5.00 uncertainty, repeated frame, 750ms, future, hopper, reboot')
    rawfile=p/'rx.bin';rawfile.write_bytes(raw+Path(__file__).with_name('synthetic.txt').read_bytes())
    z=w.analyze(rawfile,p/'mixed',False,oracle,fixture=True)
    assert z['counts']['frames']==36 and z['timing_priority']=='B3'
    print('PASS rx.bin and B3')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:test(Path(tmp),Path(sys.argv[1]))
