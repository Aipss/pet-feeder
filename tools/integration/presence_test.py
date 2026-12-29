"""Replay W1's observed presence distribution through the real host-compiled producers."""
import csv, hashlib, io, json, os, subprocess, tempfile, zipfile
from collections import Counter
from pathlib import Path
from windows.logs import parse

here=Path(__file__).resolve().parent
root=here.parents[1]
fw=root/'firmware/petfeeder'
c=fw/'components'
vis=root/'tools/vis03'
archive=root.parents[1]/'field/W1/raw/FIELD_20261230_051705_7e5c38.zip'
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='724478837342e3d92362978102d1cc8dde7e47a434843aa3a3f89801cce287f2'
with zipfile.ZipFile(archive) as z:
    rows=csv.DictReader(io.TextIOWrapper(z.open('pairs.csv'),encoding='utf-8-sig'))
    counts=Counter((int(r['vv']),int(r['presence']),int(r['roi'])) for r in rows)
assert counts=={(1,1,0):1866}
print('W1 pairs.csv (vv,presence,roi)',dict(counts))

def extract(path,start,end):
    s=path.read_text()
    assert s.count(start)==1
    return s[s.index(start):s.index(end,s.index(start))]

with tempfile.TemporaryDirectory() as work:
    tmp=Path(work)
    (tmp/'sdkconfig.h').touch()
    (tmp/'cloud_read.inc').write_text(extract(c/'onenet/cloud_task.cpp','Snapshot read()','void receive_notice'))
    # Only exclude the health counters and hardware transport from sample().
    (tmp/'monitor.inc').write_text(extract(fw/'main/integrated.cpp','void sample(bool health)',
        '    if (health) {')+'    (void)health;\n}\n')
    idf=Path(os.getenv('IDF_PATH',Path.home()/'esp/esp-idf'))
    cj=idf/'components/json/cJSON'
    subprocess.run(['cc','-c',cj/'cJSON.c','-o',tmp/'json.o'],check=True,timeout=20)
    inc=[tmp,here,vis,vis/'mocks',cj,c/'vision_core',c/'behavior_core',c/'system_state',c/'onenet']
    src=[here/'presence_test.cpp',vis/'device.cpp',c/'vision_core/vision_state.cpp',
         c/'vision_core/roi.cpp',c/'system_state/system_state.cpp',c/'behavior_core/behavior.cpp',
         c/'onenet/protocol.cpp',tmp/'json.o']
    subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-DVIS04_STANDALONE=1',
        '-DCONFIG_PETFEEDER_SENSE_IOT=1','-DCONFIG_PETFEEDER_SENSE_IOT_FULL=1',
        '-DCONFIG_INT01B=1',*['-I'+str(d) for d in inc],*src,'-o',tmp/'test'],check=True,timeout=60)
    lines=iter(subprocess.check_output([tmp/'test'],timeout=15).splitlines())

seen=Counter()
examples={}
for header in lines:
    tag,p,b,event=header.split()
    assert tag==b'EXPECT'
    p,b=int(p),int(b)
    params=json.loads(next(lines))['params']
    examples.setdefault(p,params)
    assert params['vision_valid']['value'] is (p in (1,2))
    if p==0:
        assert 'pet_present' not in params
    else:
        assert params['pet_present']['value'] is (p==2)
        assert params['pet_present']['time']==params['vision_valid']['time']
    row=parse(next(lines)+b'\n')
    assert (row['type']=='@V4') == (event==b'1')
    if row['type']=='@V4':
        assert row['vision_valid']==int(p in (1,2))
        assert row['pet_present']==[None,0,1][p]
        assert row['behavior_valid']==int(b in (1,2)) and row['behavior_state']==b
        if sum(seen.values())<=1866:assert row['pet_in_roi_raw']==0
        row=parse(next(lines)+b'\n')
    assert row['type']=='@D1' and (row['vv'],row['presence'])==(int(p in (1,2)),p)
    seen[p,b]+=1
assert sum(seen.values())==1889
print('Host simulation (Presence, Rule A)',dict(seen))
assert set(seen)=={(0,0),(1,1),(2,0),(2,1),(2,2)}
print('PRESENCE_ENUM_AUDIT PASS\nPRESENCE_CLOUD_MAPPING PASS\nPRESENCE_UNKNOWN_HANDLING PASS')
