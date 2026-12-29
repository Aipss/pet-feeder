"""Receive-only decoders. Host clock and board clock are kept separate."""
import re, math, csv, io
from collections import deque

D1='ms heap psram drops pin1 pin2 frame vv presence roi reason capture infer score'.split()
for k in ('h','b'):
    D1 += [k+x for x in ('','v','s','c','rev','ms','raw')]
for k in ('r','t'):
    D1 += [k+x for x in ('temp','rh','v','ms')]
COLS=['source','mode','seconds','profile']+D1+['fps','fault','event','bad','age','v_age','h_age','b_age','r_age','t_age']
def csvtext(rows,fields=COLS):
    f=io.StringIO(newline='')
    w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
    w.writeheader()
    for row in rows:
        w.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for k,v in row.items()})
    return f.getvalue()

def number(x):
    n=float(x)
    return n if math.isfinite(n) else None

def lines(path):
    start=None
    pos=0
    with path.open('rb') as f:
        for raw in f:
            if len(raw)>4096 or not raw.endswith(b'\n'): continue
            s=raw.decode('utf-8','replace').strip()
            match=re.match(r'([0-9.]+) RX (.*)',s)
            if match:
                t=float(match[1]);s=match[2]
            else:
                match=re.findall(r'I \((\d+)\)',s)
                if not match:continue
                t=int(match[-1])/1000
            if start is None:start=t
            pos=max(pos,t-start)
            yield round(pos,4),s

class Decoder:
    def __init__(self):
        self.d={}
        self.times={}
        self.last=None
        self.prev=None
        self.bad=0
        self.photo=None
        self.parts=None
        self.events=deque(maxlen=100)
        self.rows=deque(maxlen=7200)
        self.event=''
    def note(self,t,msg):
        self.events.append([round(t,2),msg])
        self.event=msg
    def feed(self,s,t):
        try:
            return self.parse(s,t)
        except (ValueError,IndexError,KeyError,TypeError,OverflowError):
            self.bad+=1
            return False
    def parse(self,s,t):
        if s.startswith('@J '):
            _,i,p,n,b=s.split()
            i,p,n=int(i),int(p),int(n)
            if p==0:self.parts=(i,n,bytearray())
            if not self.parts or self.parts[:2]!=(i,n) or not 0<n<=32768 or len(self.parts[2])!=p:
                self.parts=None
                raise ValueError()
            buf=self.parts[2]
            buf.extend(bytes.fromhex(b))
            if len(buf)>=n:
                self.parts=None
                if len(buf)!=n or not buf.startswith(b'\xff\xd8') or not buf.endswith(b'\xff\xd9'):raise ValueError()
                self.photo=(i,t,bytes(buf))
            return False
        stamps=list(re.finditer(r'I \((\d+)\) ',s))
        a={}
        if stamps:
            s=s[stamps[-1].end():]
            a['ms']=int(stamps[-1][1])
        fields=dict(re.findall(r'(\w+)=([^ ]+)',s))
        if s.startswith('@D1 '):
            vals=s.split()
            if len(vals)!=len(D1)+2 or vals[-1]!='#':raise ValueError()
            a={k:(number(v) if k in ('h','b','rtemp','rrh','ttemp','trh','score') else int(v)) for k,v in zip(D1,vals[1:-1])}
            if any(a[k] not in (0,1) for k in 'pin1 pin2 vv roi hv bv hs bs hc bc rv tv'.split()) or a['presence'] not in (0,1,2):raise ValueError()
            if a['infer']<0:a['infer']=None
            else:a['infer']/=1000
            if a['score'] is not None and a['score']<0:a['score']=None
            a.update(profile='DEMO-01-SENSE',fault='引脚读回异常' if a['pin1'] or a['pin2'] else '')
        elif s.startswith('@R2 '):
            if not s.endswith(' #'):raise ValueError()
            _,profile,event,*_=s.split()
            a.update(profile=profile,ms=int(fields['at_us'])//1000,pin1=int(fields['GPIO1']),
                     fault=fields['reason'] if fields['fault']=='1' else '')
            if 'heap_min' in fields:a['heap_min']=int(fields['heap_min'])
            self.note(t,event+' · '+fields['state']+' / '+fields['reason'])
        elif stamps and s.startswith('weighing: DATA '):
            k={'hopper':'h','bowl':'b'}[s.split()[2]]
            for key,col in [('raw','raw'),('weight_valid','v'),('stable','s'),('calibrated','c'),('calibration_revision','rev'),('sample_time_ms','ms')]:
                a[k+col]=int(fields[key])
            a[k]=number(fields['weight_g'])
            if not fields.get('error','').isdigit():raise ValueError()
        elif stamps and s.startswith('vision: frame='):
            a.update(frame=int(fields['frame']),presence=int(fields['presence']),vv=int(fields['valid']),reason=int(fields['reason']))
        elif stamps and s.startswith('uart_env: ') and 'sample_time_ms' in fields:
            k={'ROOM':'r','TANK':'t'}[s.split()[1]]
            a[k+'ms']=int(fields['sample_time_ms']);a[k+'v']=int(fields['valid'])
        elif stamps and s.startswith('peripheral_i2c: SSD1309 internal free='):
            a.update(heap=int(fields['free']))
        else:return False
        if 'ms' not in a:return False
        if a['ms']+3000<self.d.get('ms',0):
            self.d.clear();self.prev=None;self.times.clear();self.photo=None
            self.note(t,'设备时基回退 · 重新同步')
        if 'frame' in a and a['frame']:
            stamp=a.get('capture',a['ms'])
            if self.prev and a['frame']>self.prev[0] and stamp>self.prev[1]:
                a['fps']=round((a['frame']-self.prev[0])*1000/(stamp-self.prev[1]),2)
            if not self.prev or self.prev[0]!=a['frame']:
                self.prev=(a['frame'],stamp)
                if 'capture' not in a or a['presence']!=self.d.get('presence'):
                    self.note(t,'帧 '+str(a['frame'])+' · '+{0:'未知',1:'区域无宠物',2:'宠物进入区域'}.get(a['presence'],'未知'))
        for k in 'hbrt':
            if k+'v' in a:
                if a[k+'v']!=self.d.get(k+'v'):self.note(t,dict(h='粮仓称重',b='猫碗称重',r='室内环境',t='粮仓环境')[k]+(' · 有效' if a[k+'v'] else ' · 无效'))
                self.times[k]=t
        if 'vv' in a:self.times['v']=t
        if a.get('fault') and a.get('fault')!=self.d.get('fault'):self.note(t,'故障 · '+a['fault'])
        if not self.d:self.note(t,'开始接收设备记录')
        self.last=t
        self.d.update(a)
        return True
    def snapshot(self,t):
        a=dict(self.d,seconds=round(t,3),bad=self.bad,event=self.event)
        sense=a.get('profile')=='DEMO-01-SENSE'
        a['age']=None if self.last is None else round(max(0,t-self.last),3)
        for k in 'hbrtv':
            age=t-self.times[k] if k in self.times else None
            if age is not None and sense:
                ms=a.get('capture' if k=='v' else k+'ms',-1)
                age=age+(a['ms']-ms)/1000 if 0<=ms<=a['ms'] else 999
            a[k+'_age']=None if age is None else round(age,3)
            ttl=(.75 if sense else 2.5) if k in 'hb' else (2 if k=='v' else (3.5 if sense else 13))
            if age is None or age>=ttl or not a.get(k+'v'):
                if age is not None:a[k+'v']=0
                for field in ({'h':['h','hs'],'b':['b','bs'],'v':['presence','roi','score','infer'],'r':['rtemp','rrh'],'t':['ttemp','trh']}[k]):a[field]=None
        if a['v_age'] is None or a['v_age']> (2 if sense else 14):a['fps']=None
        return a
