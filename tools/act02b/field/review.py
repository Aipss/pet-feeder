"""Offline audit. Run at the repository root with Python -B."""
from pathlib import Path
import csv,hashlib,json,subprocess,sys
z=Path('dist/windows_flash/PetFeeder-ACT02B.zip')
assert hashlib.sha256(z.read_bytes()).hexdigest()=='e2bb9c921ad379007ed191c2929a1a48d08ecee82e9d478151fff387effab583'
sys.path.insert(0,str(z.resolve()))
import bench,board
flash,trial=[Path('logs/act02b')/x for x in ('20261229-030358-092703','20261229-031250-860722')]
assert board.digest(flash/'partition.bin')==board.PART and board.digest(flash/'previous.bin')==board.PREVIOUS
log=(flash/'stage-2.log').read_text()
assert 'Wrote 2980448 bytes' in log and 'Hash of data verified.' in log
read=lambda p: json.loads((trial/p).read_text())
s=bench.report(trial/'rx.log')
assert s==read('summary.json') and s['exchange'] and not s['digital_samples_ok']
assert read('failure.json')==dict(go='ACK',retry=False,error='HOLD, no retry')
d=s['last']
io=[json.loads(x) for x in (trial/'io.jsonl').read_text().splitlines()]
tx=[bytes.fromhex(x['attempt']) for x in io if 'attempt' in x]
assert [len(x) for x in tx]==[x['written'] for x in io if 'written' in x]
sid,t=d['sid'],d['token']
assert tx==[b'B status\n',f'B arm {sid} 1 1500\n'.encode(),f'B GO {t} {sid}\n'.encode(),
            *[f'B beat {t} {i}\n'.encode() for i in (1,2,3)],b'\x03']
assert d['seq']==3 and d['delta']==[18,0,0,0,0] and d['count']==8 and d['hz']==80000000
assert d['fault'] and d['why']==1 and d['confirmed'] and d['restored'] and d['intact']
assert not any(d[k] for k in ('en','out','pad','overflow','rewrites','inbits','outbits'))
edges=[d[f'e{i}'][1] for i in range(8)]
us=[(v-edges[0])/80 for v in edges]
with (trial/'capture.csv').open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
assert len(rows)==4
for i,row in enumerate(rows):
    assert us[2*i+1]-us[2*i]==float(row['width_us'])==1500.25
    if i:assert us[2*i]-us[2*i-2]==float(row['period_since_previous_us'])==20000
est=edges[0]/80-(d['pwm']-d['start'])
print('PASS flash backup hashes, write verification, original ZIP replay, JSON, CSV and TX')
print('GO=1 heartbeat=3 STOP=1; window_us',s['software_us'],'edges relative us',us)
print('Assuming counter zero near capture start: first rise us from PWM',est,'next extrapolated rise',est+80000)
print('Observed 4/5; original fault=1 HOLD. Start phase is an estimate, not an aligned timestamp.')
# Replay exact edges in the production C++ checker. Perturbations are synthetic.
p=Path('firmware/petfeeder/build/host-act02b')
p.mkdir(parents=True,exist_ok=True)
src=p/'field.cpp'
src.write_text('''#include "capture.hpp"
#include <cassert>
int main(){
 pad2::Report r{};
 r.hz=80000000;r.elapsed_us=214448;r.before_low=r.after_low=r.unchanged=true;
'''+''.join(f'r.edges[r.count++]={{{x}u,{int(i%2==0)}}};\n' for i,x in enumerate(edges))+'''
 assert(!pad2::check(r,1500,5,240,800));
 // Synthetic preceding pair, leaving observed edges and deadline untouched.
 for(int i=7;i>=0;--i)r.edges[i+2]=r.edges[i];
 r.edges[0]={r.edges[2].ticks-1600000,true};
 r.edges[1]={r.edges[3].ticks-1600000,false};r.count=10;
 assert(pad2::check(r,1500,5,240,800));
 r.edges[0].ticks+=1000;
 assert(!pad2::check(r,1500,5,240,800));
}''')
subprocess.run(['g++','-std=c++20','-Itools/actuator02/capture/main',src,'-o',p/'field'],check=True)
subprocess.run([p/'field'],check=True,timeout=5)
print('PASS C++ checker rejected field data, accepted synthetic five, rejected malformed first pulse')
