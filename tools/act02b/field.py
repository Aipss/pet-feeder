"""Replay recorded GPIO samples through the exact new classifier. No board access."""
import json,subprocess
from pathlib import Path
src,=Path('logs/ACT02A-CLIENT2/logs').glob('*214859*/summary.json')
d=json.loads(src.read_text())
assert d['complete_exchange'] and d['post_stop']['fault'] and d['tx_fail_delta']==0
h=Path('firmware/petfeeder/build/host-act02b')
init=['audit::Trace t;']
for row in d['slow']:
    init.append('t.add(%dLL,%d,%d,true);'%(row['board_us'],row['input'],row['latch']))
for row in d['short']:
    init.append('t.fast[t.m++]={%du,%du,%du,%du};'%(row['ccount_start'],row['raw_in'],row['raw_out'],row['ccount_end']))
init.append('t.before=%d;t.writes=%d;'%(d['rewrite_before'],d['retries']))
(h/'field.cpp').write_text('#include "engine.hpp"\n#include <iostream>\nint main(){'+''.join(init)+'''
for(bool evidence:{false,true}){
    auto r=audit::grade(t,evidence,true);
    std::cout<<r.event<<" "<<r.low<<" confirmed="<<r.confirmed<<" fault="<<r.fault<<" rail=UNKNOWN next=0"<<std::endl;
}}''')
subprocess.run(['g++','-std=c++20',h/'field.cpp','-o',h/'field'],check=True)
out=subprocess.check_output([h/'field'],text=True,timeout=2)
assert 'EVIDENCE_INCOMPLETE UNCONFIRMED confirmed=0 fault=1' in out and 'TRANSIENT_READBACK_HIGH LOW_AFTER_REWRITE confirmed=1 fault=1' in out
print(src,'original:',d['class'],'\nACT02B offline replay with incomplete vs verified exchange:')
print(out)
