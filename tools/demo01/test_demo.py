import os,pty,time,tempfile,io,zipfile,json,csv,select,serial
from pathlib import Path
from types import SimpleNamespace
import app,data
def frame(ms=1000,h=120,b=2):
    return f'@D1 {ms} 79000 100000 0 0 0 {ms//400} 1 2 1 0 {ms-300} 305123 0.88 {h} 1 1 1 7 {ms-50} -537333 {b} 1 1 1 12 {ms-60} 455000 23.42 55 1 {ms-100} 24.31 56 1 {ms-120} #'
def request(s,path,body=None,origin='http://127.0.0.1:8717'):
    out=io.BytesIO()
    method='POST' if body else 'GET'
    content=json.dumps(body).encode() if body else b''
    req=f'{method} {path} HTTP/1.0\r\nHost: 127.0.0.1:8717\r\nOrigin: {origin}\r\nX-Pet: 1\r\nContent-Length: {len(content)}\r\n\r\n'.encode()+content
    r=SimpleNamespace(makefile=lambda *args:io.BytesIO(req),sendall=out.write)
    app.Handler(r,('127.0.0.1',3210),SimpleNamespace(host='127.0.0.1:8717',sys=s))
    return out.getvalue()
def wait(f):
    for _ in range(100):
        if f():return
        time.sleep(.01)
    raise AssertionError('timeout')
def run(folder):
    with zipfile.ZipFile(app.ROOT.parents[1]/'dist/windows_demo/PetFeeder-DEMO-01.zip') as z:z.extractall(folder)
    app.ROOT=folder
    s=app.System(folder/'records')
    assert len(s.files())==6
    for f in sorted(s.files()):
        s.control(dict(op='replay',file=f))
        s.control(dict(op='speed',speed=8));s.control(dict(op='play'))
        assert not s.play and s.speed==8
        s.control(dict(op='seek',pos=s.total))
        print(f,'s',s.total,'decoded',len(s.dec.rows),'bad',s.dec.bad)
        assert len(s.dec.rows)>0 and all(a.get('rtemp') is None for a in s.dec.rows)
        if '211553' in f:assert s.state()['a']['fault']=='gpio_readback_fault'
        if '215939' in f:assert s.dec.d['fps']>0 and s.dec.d['hrev']==7 and s.dec.d['brev']==12
        if '225210' in f:assert max(a.get('b') or 0 for a in s.dec.rows)>120
        s.advance(0);assert s.pos==0
    s.replay(next(f for f in s.files() if '225210' in f));s.advance(65.5)
    assert s.state()['a']['h']==170.18
    for url in ['/','/app.js','/style.css','/api','/files','/csv']:
        res=request(s,url)
        assert b'200 OK' in res[:50],res[:120]
        if url=='/csv':assert b'170.18' in res
    assert b'403' in request(s,'/control',{'op':'close'},'http://example.org')[:30]
    assert b'400' in request(s,'/control',{'op':'move'})[:30]
    assert b'200' in request(s,'/control',{'op':'close'})[:30]
    print('PASS HTTP handler in-memory, origin, CSV, replay seek/pause and read-only gate')
    d=data.Decoder()
    assert not d.feed(frame()[:-3],0) and d.bad==1
    assert d.feed(frame(),0)
    a=d.snapshot(0)
    assert a['infer']==305.123 and a['ttemp']==24.31 and a['h']==120
    assert d.snapshot(.8)['h']==None and d.snapshot(4)['rtemp']==None
    assert d.feed(frame(1400),.4) and d.d['fps']==2.5
    d.feed('@J 2 0 6 ffd8',0);d.feed('@J 2 3 6 1234ffd9',0);assert d.photo is None
    d.feed('@J 3 0 6 ffd8',0);d.feed('@J 3 2 6 1234ffd9',0);assert d.photo[0]==3
    def allow(a=a,g=20,visit=False,hist=()):return app.decision(a,g,'自动',visit,hist,60)=='允许模拟'
    assert allow() and not allow(g=51) and not allow(visit=True) and not allow(hist=[(0,10)])
    for k,v in [('b',8),('h',21),('presence',0),('hs',0),('bc',0),('h_age',1),('fault','error'),('bv',0),('bms',0)]:
        assert not allow(dict(a,**{k:v})),k
    assert app.delta({'h':100,'b':21.5},120,2)==dict(loss=20,gain=19.5,diff=.5)
    print('PASS D1, JPEG chunk order, invalid/stale, FPS, mass balance and 12 decision gates')
    master,slave=pty.openpty()
    p=serial.Serial(os.ttyname(slave),115200,timeout=.025)
    s.attach(p,'COM17')
    s.control({'op':'record'})
    os.write(master,b'x'*5100+b'\n'+frame().encode()[:21]);time.sleep(.08)
    assert not s.dec.rows
    os.write(master,frame().encode()[21:]+b'\n')
    wait(lambda:len(s.dec.rows)==1)
    s.control({'op':'auto'});s.update()
    assert s.visit and s.entries[-1]['result']=='允许模拟'
    s.control({'op':'timer'});s.schedule=(0,20);s.update()
    assert s.entries[-1]['result']=='重复请求'
    s.control({'op':'move'})
    for i in range(1,4):
        os.write(master,(frame(1000+i*400,100,21.5)+'\n').encode())
        wait(lambda:len(s.dec.rows)==i+1);s.update()
    assert not s.job and s.entries[-1]['diff']==.5
    assert not select.select([master],[],[],.04)[0]
    os.write(master,b'@D1 999');os.close(master);wait(lambda:s.mode=='idle')
    os.close(slave)
    p=next(s.folder.glob('20*.csv'))
    assert len(list(csv.DictReader(p.open(encoding='utf-8-sig'))))==4
    s.replay(p.with_suffix('.log').name);s.advance(s.total)
    assert len(s.dec.rows)==4 and s.state()['a']['b']==21.5
    print('PASS PTY only: no TX, oversize, split, incomplete disconnect, visit, timer, manual transfer 3 stable samples, CSV and recorded replay')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t:run(Path(t))
