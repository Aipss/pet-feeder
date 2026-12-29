"""Read-only R3 evidence and synthetic timing checks. Run at repository root."""
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile
from collections import defaultdict

src, = Path('reference/hardware').glob('*Final_1.epro2')
assert hashlib.sha256(src.read_bytes()).hexdigest() == 'f33aab402a87af12877543d8b40b1e2c336bfec25f7a4a3aee01b082a3e60911'
with ZipFile(src) as z:
    entry, = [p for p in z.namelist() if p.endswith('.epru')]
    lines = z.read(entry).decode().splitlines()
parts,refs,nets = {},{},defaultdict(list)
for n,line in enumerate(lines,1):
    if '||' not in line.rstrip('|'):
        continue
    h,d = map(json.loads,line.rstrip('|').split('||',1))
    t = h['type']
    if t=='DOCHEAD':
        doc=d['docType']
    if doc!='PCB':
        if 'GPIO1_BRD' in line or (t=='ATTR' and d.get('key')=='Designator' and d.get('value') in ('R3','U6','Q4')):
            print(doc,n,d.get('value'),d.get('parentId'),d.get('x'),d.get('y'))
        continue
    if t=='COMPONENT':
        parts[h['id']]=d
    if t=='ATTR' and d.get('key')=='Designator':
        refs[d['parentId']]=d['value']
    if t=='PAD_NET':
        _,key,num,_=json.loads(h['id'])
        nets[d['padNet']].append((key,num,n))
pin={}
for net,items in nets.items():
    for key,num,n in items:
        ref=refs[key]
        pin[ref+'.'+str(num)]=(net,n)
for net in ('GPIO1_BRD','$7N227','ENA_B','5V_SERVO','SERVO_PWM','GPIO2_BRD','$7N292','VBAT_B'):
    print(net,sorted(k for k,v in pin.items() if v[0]==net))
assert sorted(k for k,v in pin.items() if v[0]=='GPIO1_BRD')==['Q4.1','R3.2','U6.3']
for key,ref in sorted(refs.items(),key=lambda x:x[1]):
    name=json.loads(parts[key]['attrs'].get('DeviceName','{}')).get('name','')
    if ref in ['U3','U6','U7','U15','Q4','Q5','R3','R4','H8','R21','R22','R23','R19','U9','H6','H7','C17'] or 'ADS1115' in name or any(v[0] in ['GPIO2_BRD','$7N292'] for k,v in pin.items() if k.startswith(ref+'.')):
        print(ref,name,' '.join('%s=%s@%s'%(k,*v) for k,v in pin.items() if k.startswith(ref+'.')))
print("Synthetic active discharge to 0.25 VDD, ns. Current is assumed average, not measured")
for C in (630,1333,2000):
    print(C,'pF',[(m,round(C*2.475/m,2)) for m in (5,10,20,28)],'100k high-Z us',round(C*.1*math.log(4),2))
for us in (.1,.25,.5,1,2,5,10,20,50):
    print(us,'us: nominal CPU/APB ticks',round(240*us),round(80*us))

# Illustrative ns, common ordering only. No measured instruction or pin delays.
def model(clear,pad,visible):
    assert clear<=pad<=visible
    return (int(50<visible),int(100<clear),int(22000<visible))
for case,t in dict(H1=(10,25,80),H2=(10,120,125),H4=(75,100,105),
                   H7_pad_retry=(10,1700,1710)).items():
    assert model(*t)==(1,0,0)
    print(case,t,model(*t))
assert model(1600,1700,1710)==(1,1,0) # complete failure to clear latch inconsistent
assert model(10,25000,26000)==(1,0,1)
print('32-bit same-core modular time and fixed buffer checks')
assert (12-0xfffffff0)&0xffffffff == 28
def classify(seq):
    fault=False
    for i,x in enumerate(seq):
        if x and not fault:
            first=i
            fault=True
    return fault,first if fault else None,any(seq[i] and not seq[i-1] for i in range(1,len(seq)))
assert classify([1,0,0,0,0])==(True,0,False)
assert classify([1]*5)==(True,0,False)
assert classify([1,0,1,0,0])==(True,0,True)
assert classify([0]*5)==(False,None,False)
trace=[]
for i in range(21):
    if len(trace)<16:
        trace.append(i)
assert trace==list(range(16))
print('PASS synthetic checks, no hardware')

# Archive cross-check and decode the actual captured configuration.
r2=Path("logs/H05-B1-PWR-R2-20261223-002012-016142")
end, = [line for line in r2.with_suffix(".log").read_text().splitlines() if " end id=" in line]
assert all(k in end for k in ("gpio_readback_fault","low_read=0","off_us=59721054","at_us=59721070"))
assert not json.loads(r2.with_suffix(".json").read_bytes())["write_timeouts"]
frames=json.loads(Path("logs/H05-B1-PWR-R3-20261226-211553-797757.json").read_bytes())["diagnostics"]
for f in frames:
    m=f['mux1']
    assert m == 0x1a02 and f['pin1']==0 and f['route1']==256 and not f['gpio_hold']
    assert (m>>10)&3 == 2 and not m&(1<<15) and f['raw_oe']&6==2
    assert (f['raw_in']>>1)&1 == f['input_level'] and (f['raw_out']>>1)&1 == f['output_latch']
    print(f["event"],f["at_us"],hex(m),f["pin1"],f["input_level"],f["output_latch"])
assert (frames[-1]["last_us"]-frames[-1]["first_us"])==40002
print("PASS R2 history and R3 register snapshots")

# Synthetic budgets: never fill a missed bucket with a delayed observation.
targets=(24,60,120,240,480,1200,2400,4800,12000)
def covered(windows):
    return [x for x in targets if any(a<=x<=b for a,b in windows)]
assert covered([(48,68),(110,140)])==[60,120]
assert covered([(12100,12200)])==[]
for retry in [0,50,1000,2401,12001]:
    windows=[(retry+32*i,retry+32*i+16) for i in range(4)]
    assert all(x>=retry for x in covered(windows))
    print("hypothetical post-safety start cycle",retry,"targets overlapping read brackets only",covered(windows))
