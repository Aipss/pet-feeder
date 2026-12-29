"""Discover closed W1 exports once. Never install software or open devices."""
from pathlib import Path
import argparse,sys,json,hashlib,subprocess,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vis03'))
from analyze_w1 import load,normalize

def checksum(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def discover(root,out,expected=None,installed=None):
    if root.is_symlink() or out.resolve().is_relative_to(root.resolve()):raise ValueError('unsafe input or destination')
    out.mkdir(parents=True,exist_ok=False)
    found=[];known=set()
    for p in sorted(root.glob('FIELD_*'),key=lambda x:(not x.is_file(),x.name)):
        if p.is_symlink() or not (p.is_dir() or p.suffix=='.zip'):continue
        if p.is_dir() and not (p/'SHA256SUMS').is_file():continue
        r=dict(name=p.name,verification='PENDING_SOURCE')
        found.append(r)
        try:
            if p.is_file():
                r['sha256']=checksum(p)
                if expected and p.name in expected:
                    if r['sha256']!=expected[p.name].lower():raise ValueError('external checksum mismatch')
                    r['verification']='EXTERNAL_SHA256_MATCH'
            d,s=load(p)
            if s['source']!='FIELD':raise ValueError('source is not FIELD')
            kind,rows,b3,events,phases,counts=normalize(d,s)
            if not rows or 'SYNTHETIC' in rows[0]['session_id'] or d['raw.bin'].startswith(b'# SYNTHETIC'):
                raise ValueError('no verified FIELD session metadata')
            key=rows[0]['session_id']
            r.update(session_id=key,raw_sha256=hashlib.sha256(d['raw.bin']).hexdigest(),
                     internal_manifest='PASS',reports=len(rows),events=len(events),B3=len(b3))
            if key in known:
                r['status']='DUPLICATE_SESSION_REVIEW';continue
            path=out/(str(len(found))+'-'+r['verification'])
            cmd=['bash',str(Path(__file__).with_name('field.sh')),str(p),str(path)]
            subprocess.run(cmd,check=True,timeout=300)
            r['STRICT_REPLAY']=path.name
            if installed and installed.get(key,'').strip():
                path=path.with_name(path.name+'-installed')
                cmd[-1]=str(path)
                cmd.append('--installed');r['installation_reference']=installed[key]
                subprocess.run(cmd,check=True,timeout=300)
                r['FIELD_OFFLINE_INFERENCE']=path.name
            del d,rows,b3
            r.update(status='ANALYZED',result=path.name)
            known.add(key)
        except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile,subprocess.SubprocessError) as e:
            r.update(status='REJECTED',error=str(e)[:140])
    report=dict(root=str(root),exists=root.is_dir(),sessions=found)
    (out/'discovery.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    return report
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--root',type=Path,default=Path('/mnt/data/aipss/PetFeeder/field/W1/raw'))
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--expected',type=Path,help='JSON object: ZIP filename to independently supplied SHA256')
    a.add_argument('--installation',type=Path,help='JSON object: session ID to independent installation evidence reference')
    x=a.parse_args()
    loadjson=lambda p:json.loads(p.read_text()) if p else {}
    result=discover(x.root,x.out,loadjson(x.expected),loadjson(x.installation))
    print('Closed candidates:',len(result['sessions']))
    if any(s['status']=='REJECTED' for s in result['sessions']):sys.exit(2)
