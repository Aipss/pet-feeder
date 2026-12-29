"""Local PetFeeder demo. One serial owner. No serial write capability."""
import sys, json, time, re, threading, webbrowser, argparse, math
from datetime import datetime
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from collections import deque
from data import Decoder, lines, csvtext, COLS

ROOT=Path(__file__).resolve().parent
clock=time.monotonic
def stamp():return datetime.now().isoformat(timespec='milliseconds')
def unique():return datetime.now().strftime('%Y%m%d-%H%M%S-%f')
def pair(a):
    return all(a.get(k+'v') and a.get(k+'s') and a.get(k+'c') and a.get(k)!=None
               and 0<=a[k]<=100000 and a.get(k+'ms',-1)>=0 for k in 'hb') and abs(a['hms']-a['bms'])<=250

def decision(a,target,src,visit,history,now):
    if a.get('fault') or a.get('pin1') or a.get('pin2'):return '设备故障或引脚异常'
    if not 5<=target<=50:return '目标须为 5–50 g'
    if not pair(a):return '称重过期、异常、未稳定或不同步'
    if any(a[k+'_age']>=.75 for k in 'hb'):return '称重反馈超过 750 ms'
    if a['h']<target+5:return '余粮不足，需保留 5 g'
    if src=='自动':
        if a.get('presence')!=2:return '未确认宠物进入区域'
        if visit:return '本次到访已处理'
        if a['b']>5:return '猫碗余粮超过 5 g'
    if history and now-history[-1][0]<1800:return '模拟冷却期 30 分钟'
    if len(history)>=3 or sum(g for _,g in history)+target>60:return '模拟会话预算已满'
    return '允许模拟'

def delta(a,h,b):
    loss=h-a['h'];gain=a['b']-b
    return dict(loss=round(loss,2),gain=round(gain,2),diff=round(loss-gain,2))

class System:
    def __init__(self,folder):
        self.folder=folder
        folder.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock()
        self.port=None
        self.rec=None
        self.history=[]
        self.visit=False
        self.entries=deque(maxlen=500)
        self.job=None
        self.reset('idle','未连接')
    def reset(self,mode,name):
        self.mode=mode;self.name=name;self.dec=Decoder()
        self.start=clock();self.pos=0;self.total=0;self.idx=0;self.buf=b''
        self.play=False;self.speed=1;self.tick=clock()
        self.source=[];self.msg='';self.auto=False;self.schedule=None;self.last_auto=-60
        self.last_sample=-1;self.last_decision=-5
        if 'H04-F' in name:self.dec.d['profile']='H04-F'
    def files(self):
        return {p.name:p for d in (ROOT/'replay',self.folder) for p in d.glob('*.log') if p.is_file() and not p.is_symlink() and p.stat().st_size<=32*1024**2}
    def close(self,reason=''):
        if self.job:self.finish('中断 · '+(reason or '切换来源'))
        self.stop_record()
        if self.port:
            self.port.close()
            self.port=None
        self.reset('idle','未连接');self.msg=reason
    def replay(self,name):
        p=self.files()[name]
        self.close()
        self.reset('replay',name)
        self.source=list(lines(p))
        if not self.source:raise ValueError('没有可回放的记录')
        self.tick=clock();self.total=self.source[-1][0];self.play=True;self.advance(0)
    def advance(self,end):
        if end<self.pos:
            self.dec=Decoder();self.idx=0
            if 'H04-F' in self.name:self.dec.d['profile']='H04-F'
        while self.idx<len(self.source) and self.source[self.idx][0]<=end:
            t,s=self.source[self.idx]
            self.ingest(s,t);self.idx+=1
        self.pos=min(self.total,end)
        if self.pos>=self.total:self.play=False
    def connect(self,name):
        import serial
        if not re.fullmatch('COM[1-9][0-9]{0,2}',name):raise ValueError('端口格式错误')
        self.close()
        p=serial.Serial(baudrate=115200,timeout=.025,write_timeout=.1,xonxoff=False,rtscts=False,dsrdtr=False)
        p.dtr=False;p.rts=False;p.port=name;p.open()
        self.attach(p,name)
    def attach(self,p,name):
        self.reset('live',name);self.port=p
        threading.Thread(target=self.reader,args=(p,),daemon=True).start()
    def reader(self,p):
        discard=False
        try:
            while self.port is p:
                data=p.read(2048)
                if not data:continue
                with self.lock:
                    if self.port is not p:return
                    t=clock()-self.start
                    self.buf+=data
                    while b'\n' in self.buf:
                        raw,self.buf=self.buf.split(b'\n',1)
                        if not discard and len(raw)<=4096:
                            if self.rec:self.rec[0].write(f'{t:.6f} RX '.encode()+raw+b'\n')
                            self.ingest(raw.decode('utf8','replace').strip(),t)
                        discard=False
                    if len(self.buf)>4096:
                        self.buf=b'';discard=True;self.dec.bad+=1
        except Exception as e:
            with self.lock:
                if self.port is p:self.close('串口断开 · '+str(e))
    def ingest(self,s,t):
        if self.dec.feed(s,t):
            a=self.dec.snapshot(t)
            a.update(source=self.name,mode=self.mode)
            self.dec.rows.append(a);self.dec.event=''
            if self.rec:
                self.rec[1].write(csvtext([dict(a,host_time=stamp())],['host_time']+COLS).split('\r\n',1)[1])
            if self.mode=='live':
                self.pos=t
                if a.get('presence')==1:self.visit=False
    def record(self):
        if self.mode!='live' or self.rec:raise ValueError('需要实时连接')
        key=unique()
        raw=(self.folder/(key+'.log')).open('xb')
        out=(self.folder/(key+'.csv')).open('x',encoding='utf-8-sig',newline='')
        out.write(csvtext([],['host_time']+COLS))
        self.rec=(raw,out,key)
        self.dec.note(self.pos,'开始记录 '+key)
    def stop_record(self):
        if self.rec:
            for f in self.rec[:2]:f.close()
            self.rec=None
    def save(self,entry):
        entry=dict(host_time=stamp(),source=self.name,mode=self.mode,**entry)
        self.entries.append(entry)
        file=self.folder/('manual_transfer.csv' if entry.get('kind')=='人工转移' else 'simulation.csv')
        text=csvtext([entry],list(entry))
        if file.exists():text=text.split('\r\n',1)[1]
        with file.open('a',encoding='utf-8-sig',newline='') as f:f.write(text)
        self.dec.note(self.pos,entry['kind']+' · '+entry['result'])
    def request(self,src,g):
        a=self.dec.snapshot(self.pos)
        reason=decision(a,g,src,self.visit,self.history,clock())
        if self.job:reason='人工实验进行中'
        elif clock()-self.last_decision<2:reason='重复请求'
        self.last_decision=clock()
        if reason=='允许模拟':
            self.history.append((clock(),g))
            if src=='自动':self.visit=True
        self.save(dict(kind='模拟'+src,target=g,result=reason,h=a.get('h'),b=a.get('b'),presence=a.get('presence')))
        return reason
    def begin(self,g):
        a=self.dec.snapshot(self.pos)
        if self.job or not pair(a) or max(a['h_age'],a['b_age'])>=.75 or a.get('fault') or a.get('pin1') or a.get('pin2') or a['h']<g:
            raise ValueError('需双路稳定、非负且同步，粮仓充足且无故障')
        self.job=dict(start=stamp(),t=self.pos,h=a['h'],b=a['b'],target=g,count=0,last=a['hms'],rev=[a['hrev'],a['brev']])
        self.auto=False;self.schedule=None
        if not self.rec:self.record()
        self.job['record']=self.rec[2]
        self.dec.note(self.pos,'人工转移开始 · 请手动移粮')
    def finish(self,why):
        j=self.job
        a=self.dec.snapshot(self.pos)
        ok=why=='稳定完成'
        self.save(dict(kind='人工转移',record=j['record'],start=j['start'],seconds=round(self.pos-j['t'],2),
                       target=j['target'],result=why,h0=j['h'],b0=j['b'],h1=a.get('h'),b1=a.get('b'),
                       **(delta(a,j['h'],j['b']) if ok else dict(loss=None,gain=None,diff=None))))
        self.job=None
    def update(self):
        now=clock()
        if self.play:self.advance(self.pos+(now-self.tick)*self.speed)
        self.tick=now
        if self.mode!='live':return
        self.pos=now-self.start
        a=self.dec.snapshot(self.pos)
        if self.rec and self.pos-self.last_sample>=1:
            for f in self.rec[:2]:f.flush()
            self.last_sample=self.pos
        if self.job:
            j=self.job
            if (self.pos-j['t']>180 or a.get('fault') or a.get('pin1') or a.get('pin2')
                    or not a.get('hv') or not a.get('bv') or [a.get('hrev'),a.get('brev')]!=j['rev']):
                self.finish('中断 · 数据无效、超时或故障')
            elif not all(a.get(k+'s') and a.get(k+'c') for k in 'hb'):j['count']=0
            elif not pair(a) or max(a['h_age'],a['b_age'])>=.75:pass
            elif a['hms']!=j['last']:
                j['last']=a['hms']
                d=delta(a,j['h'],j['b'])
                j['count']=j['count']+1 if min(d['loss'],d['gain'])>=1 else 0
                if j['count']>=3:self.finish('稳定完成')
        if self.auto and not self.visit and a.get('presence')==2 and now-self.last_auto>10:
            self.request('自动',self.target);self.last_auto=now
        if self.schedule and now>=self.schedule[0]:
            self.request('定时',self.schedule[1]);self.schedule=None
    def control(self,x):
        if self.mode=='live':self.pos=clock()-self.start
        op=x['op'];g=float(x.get('g',20))
        if not 5<=g<=50:raise ValueError('目标范围 5–50 g')
        if op=='connect':self.connect(x['port'])
        elif op=='close':self.close()
        elif op=='replay':self.replay(x['file'])
        elif op=='play' and self.mode=='replay':
            if self.pos>=self.total:self.advance(0)
            self.play=not self.play;self.tick=clock()
        elif op=='seek' and self.mode=='replay':self.advance(max(0,min(float(x['pos']),self.total)))
        elif op=='speed' and x['speed'] in (.5,1,2,4,8,16):self.speed=x['speed']
        elif self.mode!='live':raise ValueError('仅实时模式支持记录与实验')
        elif op=='record':
            if self.job:raise ValueError('请先结束人工实验')
            if self.rec:self.stop_record()
            else:self.record()
        elif op=='manual':return self.request('人工',g)
        elif op=='auto':self.auto=not self.auto;self.target=g
        elif op=='timer':self.schedule=None if self.schedule else (clock()+30,g)
        elif op=='move':
            if self.job:self.finish('手动取消')
            else:self.begin(g)
        else:raise ValueError('无此操作')
    def state(self):
        a=self.dec.snapshot(self.pos)
        j=dict(self.job) if self.job else None
        if j and a.get('h')!=None and a.get('b')!=None:j.update(delta(a,j['h'],j['b']))
        img=self.dec.photo
        return dict(mode=self.mode,name=self.name,t=self.pos,total=self.total,play=self.play,speed=self.speed,
            a=a,events=list(self.dec.events)[-14:],job=j,history=list(self.entries)[-8:],rec=self.rec[2] if self.rec else '',
            auto=self.auto,timer=round(self.schedule[0]-clock()) if self.schedule else None,msg=self.msg,
            image=img[0] if img and self.pos-img[1]<5 else None,
            points=[[r.get(k) for k in ('seconds','h','b','rtemp','ttemp','rrh','trh','fps')] for r in self.dec.rows if r['seconds']>=self.pos-300])
    def run(self):
        while True:
            with self.lock:
                try:self.update()
                except Exception as e:
                    self.play=False;self.auto=False;self.schedule=None;self.job=None;self.msg=str(e)
            time.sleep(.08)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,mime='application/json',status=200):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(data)));self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        key=urlsplit(self.path).path
        if self.headers.get('Host')!=self.server.host:return self.send_error(403)
        with self.server.sys.lock:
            s=self.server.sys
            if key=='/api':out=s.state()
            elif key=='/files':out=list(s.files())
            elif key=='/photo':
                if not s.dec.photo:return self.send_error(404)
                out=s.dec.photo[2]
            elif key=='/csv':out=csvtext(list(s.dec.rows))
            elif key in ('/','/app.js','/style.css'):
                out=(ROOT/'web'/('index.html' if key=='/' else key[1:])).read_bytes()
            else:return self.send_error(404)
        if key=='/csv':
            self.send_response(200);self.send_header('Content-Disposition','attachment; filename="PetFeeder.csv"')
            self.send_header('Content-Type','text/csv; charset=utf-8');self.end_headers();self.wfile.write(out.encode('utf-8-sig'));return
        self.reply(out,{'/':'text/html; charset=utf-8','/app.js':'text/javascript','/style.css':'text/css','/photo':'image/jpeg'}.get(key,'application/json'))
    def do_POST(self):
        if (self.path!='/control' or self.headers.get('Host')!=self.server.host or
            self.headers.get('Origin')!='http://'+self.server.host or self.headers.get('X-Pet')!='1'):
            return self.send_error(403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=1024:raise ValueError()
            x=json.loads(self.rfile.read(n))
            with self.server.sys.lock:msg=self.server.sys.control(x)
            self.reply(dict(ok=True,message=msg))
        except Exception as e:self.reply(dict(ok=False,message=str(e) or '操作失败'),status=400)

def server(s,port):
    h=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    h.host='127.0.0.1:'+str(h.server_port);h.sys=s
    return h
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--no-browser',action='store_true')
    p.add_argument('--port',type=int,default=8717)
    args=p.parse_args()
    s=System(ROOT/'records')
    h=server(s,args.port)
    with s.lock:
        default=next((f for f in s.files() if '215939' in f),None)
        if default:s.replay(default)
    threading.Thread(target=s.run,daemon=True).start()
    print('http://'+h.host,flush=True)
    if not args.no_browser:webbrowser.open('http://'+h.host)
    try:h.serve_forever()
    finally:
        with s.lock:s.close()
