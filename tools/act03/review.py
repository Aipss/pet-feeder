"""Read-only ACT03 field replay, no serial access."""
from pathlib import Path
import hashlib,json,sys,zipfile
assert __debug__
z=Path('dist/windows_flash/PetFeeder-ACT03-B1.zip')
assert hashlib.sha256(z.read_bytes()).hexdigest()=='d5476089845329bb33124ef1dd189f3441e5e55549b7676dda1582687310b01a'
sys.path.insert(0,str(z.resolve()))
import board,bench
root=Path("logs/act03-b1/logs")
f=root/"20261229-181721-132398"
r=root/"20261229-183557-694115"
assert board.digest(f/'partition.bin')==board.PART and board.digest(f/'previous.bin')==board.PREVIOUS
with zipfile.ZipFile(z) as a: size=len(a.read('app.bin'))
stage=(f/'stage-2.log').read_text()
assert f'Wrote {size} bytes' in stage and 'at 0x00010000' in stage and 'Hash of data verified.' in stage
pre=bench.report(r/'preflight/rx.log')['last']
frames=[bench.parse(x) for x in (r/'rx.log').read_bytes().splitlines() if x.startswith(b'@B ')]
bench.accept(pre,frames[0])
read=lambda name:json.loads((r/name).read_text())
s=bench.report(r/'rx.log')
assert s==read("summary.json") and s['exchange'] and not s['digital_samples_ok']
d=s['last']
assert d['fault']==d['before']==d['rewrites']==d['inbits']==d['confirmed']==1
assert d['event']=='TRANSIENT_READBACK_HIGH' and d['low']=='LOW_AFTER_REWRITE' and d['rail']=='UNKNOWN'
assert not any(d[k] for k in ('en','out','pad','pwm','outbits','late','bad','extra_latch','next'))
assert d['seq']==24 and d['delta']==[27,0,0,0,0] and d['why']==1
def sent(p):
    io=[json.loads(x) for x in p.read_text().splitlines()]
    tx=[bytes.fromhex(x['attempt']) for x in io[::2]]
    assert [len(x) for x in tx]==[x['written'] for x in io[1::2]]
    return tx
sid,t,b=d['sid'],d['token'],d['boot']
assert sent(r/'preflight/io.jsonl')==[b'B status\n']
assert sent(r/'io.jsonl')==[b'B status\n',f'D arm {sid} 2 1000 {b}\n'.encode(),f'D GO {t} {sid}\n'.encode(),
    *[f'D beat {t} {i}\n'.encode() for i in range(1,25)],b'\x03']
print('Archive replay OK. GO=1, beats=24, stop acknowledged. Trial HOLD.')
print('reset before preflight',pre['reset'],'software us',s['software_us'],d['event'],d['low'])
for i in range(4):
    a,x,y,c=d[f'p{i}']
    assert not ((x|y)&2)
    print(i,(a-d['p0'][0])/240,'us from p0, IN0 OUT0')
print("slow offsets us",[x-d['end'] for x in d['ticks']])
for n in ['default.json','removal.json','failure.json']:print(n,read(n))
