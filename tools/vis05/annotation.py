"""Blind indexing and strict separation of animal behavior from background rows."""
from pathlib import Path
import argparse,csv,hashlib,json,sys,collections
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vis03'))
from evaluate import evaluate
def read(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write(p,r):
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(r[0]));w.writeheader();w.writerows(r)
def index(p,d,images=None):
    records=[]
    for r in read(p):
        if images:
            if r['matched']!='True':continue
            path=images/r['filename']
            if path.parent!=images or path.is_symlink():raise ValueError('path')
            source='W1';session=images.name;frame=r['frame_id']
        else:
            path=Path(r['source_path']);source=r['sample_id'].split('_')[0]
            session=r['notes'];frame=r['frame_index']
        h=hashlib.sha256(path.read_bytes()).hexdigest()
        if images and h!=r['sha256']:raise ValueError('JPEG mismatch')
        records.append(dict(sample_id=h[:18],source=source,session_id=session,frame_id=frame,image_path=str(path),sha256=h))
    if not records or len(set(r['sample_id'] for r in records))!=len(records):raise ValueError('empty or duplicate media')
    records.sort(key=lambda r:r['sample_id'])
    d.mkdir(exist_ok=False)
    write(d/'annotation_index.csv',records)
    write(d/'annotation_blind.csv',[dict(sample_id=r['sample_id'],image_path=r['image_path'],animal_id='',scene_id='',
        source_video_id='',annotator='',annotation_reason='',independent_label='',evidence_type='',lux='',split='') for r in records])
def score(index,labels,pred,d):
    ids={r['sample_id'] for r in read(index)}
    rows=read(labels);preds=read(pred)
    for data in [rows,preds]:
        keys=[r['sample_id'] for r in data]
        if len(keys)!=len(set(keys)) or set(keys)-ids:raise ValueError('duplicate or unlinked IDs')
    if {r['sample_id'] for r in rows}!=ids:raise ValueError('incomplete review')
    allowed={'EATING','NOT_EATING','NO_PET','UNCERTAIN','EXCLUDE'}
    selected=[];system=collections.Counter()
    for r in rows:
        k=r['independent_label']
        if k not in allowed or not r['annotator'].strip() or not r['annotation_reason'].strip():raise ValueError('review incomplete')
        if k in ('EXCLUDE','UNCERTAIN'):continue
        if k=='NO_PET':
            if r['evidence_type']!='REAL_SCENE':raise ValueError('no-pet source')
        elif r['evidence_type']!='REAL_PET':raise ValueError('not independent pet evidence')
        else:selected.append(dict(r,eating_label=k,pet_present='1'))
        system[k]+=1
    if not selected:raise ValueError('no independent pet truth')
    d.mkdir(exist_ok=False)
    write(d/'pet_truth.csv',selected)
    for k in ('a','b'):
        mapping={p['sample_id']:p['rule_'+k+'_state'] for p in preds}
        subset=[dict(sample_id=r['sample_id'],prediction=mapping[r['sample_id']]) for r in selected if r['sample_id'] in mapping]
        if not subset:raise ValueError('no linked predictions')
        path=d/f'pred_{k}.csv';write(path,subset)
        evaluate(d/'pet_truth.csv',path,d/k)
        counts=collections.Counter((r['independent_label'],mapping.get(r['sample_id'],'MISSING')) for r in rows if r['independent_label'] in system)
        write(d/f'system_{k}.csv',[dict(truth=x,prediction=y,n=n) for (x,y),n in counts.items()])
    (d/'system_labels.json').write_text(json.dumps(system))
if __name__=='__main__':
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest='op',required=True)
    i=sub.add_parser('index');i.add_argument('source',type=Path);i.add_argument('out',type=Path);i.add_argument('--images',type=Path)
    s=sub.add_parser('score')
    for name in ['index','labels','pred','out']:s.add_argument(name,type=Path)
    x=a.parse_args()
    if x.op=='index':index(x.source,x.out,x.images)
    else:score(x.index,x.labels,x.pred,x.out)
