from pathlib import Path
import sys,json,hashlib,csv,zipfile,collections
import analyze_w1 as w
from PIL import Image
p=Path(sys.argv[1])
assert hashlib.sha256(p.read_bytes()).hexdigest()=='724478837342e3d92362978102d1cc8dde7e47a434843aa3a3f89801cce287f2'
d,s=w.load(p)
assert s['source']=='FIELD'
z=zipfile.ZipFile(p)
assert {l.split('  ')[1] for l in z.read('SHA256SUMS').decode('utf-8-sig').splitlines()}==set(d)
root=Path('private');root.mkdir()
with open('source_manifest.csv','w') as f:
 wr=csv.writer(f);wr.writerow(['file','bytes','sha256'])
 for n,b in dict(d,SHA256SUMS=z.read('SHA256SUMS')).items():
    assert Path(n).name==n
    (root/n).write_bytes(b)
    wr.writerow([n,len(b),w.digest(b)])
    if n.endswith('.jpg'):
        with Image.open(root/n) as im:im.load()
_,rows,b3,events,stages,counts=w.normalize(d,s)
assert all(r['session_id']==p.stem for r in rows)
assert all(a['sec']<=b['sec'] for a,b in zip(events,events[1:]))
assert all(float(a['end'])<=float(b['start']) for a,b in zip(stages,stages[1:]))
print(len(d),len(events),len(stages),counts,len(b3))
for i in (1,2):
 info=w.analyze(p,Path('E'+str(i)),installed=i==2,oracle=Path('tmp/oracle'))
 print({k:info[k] for k in ['cpp_compared','raw_jpeg','bad_jpeg','indexed','frame_gaps','repeated','rollbacks']})
for r in rows:
 r.update(presence=2,present=True,evidence='REAL_WEIGHT_SYNTHETIC_PRESENCE')
 r['reason4']=w.screen(r)
print('E3',w.replay(rows,True,Path('tmp/oracle')))
Path('E3').mkdir();w.write(Path('E3'),'frames',rows,'report session_id epoch frame')
