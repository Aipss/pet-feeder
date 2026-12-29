"""Read-only R1 review companion. No signing, motion or authorization endpoint."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from restore import check,sha,load,record,verify,APP
import pcb


def manifest():
    return dict(load(ROOT/'manifest.json'),retired_boots=load(ROOT/'RECOVERY_MANIFEST.json')['retired_boots'])


def read(path):
    with zipfile.ZipFile(path) as z:
        check(z.namelist()==['request.json'] and z.infolist()[0].file_size<=8192,'request format')
        return json.loads(z.read('request.json'))


def digital(req):
    d=req.get('status') or {}
    return (req.get('app')==APP and req.get('client')==pcb.CLIENT and req.get('supply')==pcb.POWER
            and set(d)==set(pcb.FIELDS) and d['rev']==400 and d['profile']==3
            and d['reset'] in (1,11) and d['cfg']==1 and d['rail']=='UNKNOWN'
            and type(d['boot']) is int and 0<d['boot']<2**32 and len(d['total'])==5
            and not any(d['total'][1:])
            and not any(d[k] for k in 'phase en out pad fault hard anomalies routed'.split()))


def report(path, latest, manifest, field, ticket=None, observation=None, decision='PENDING'):
    req=read(path)
    d=req.get('status') or {}
    boot=d.get('boot')
    expired=boot in manifest['retired_boots'] or (latest is not None and
             (read(latest).get('status') or {}).get('boot')!=boot)
    issues=req.get('issues',[])
    fresh=(not expired and latest is not None and path.read_bytes()==latest.read_bytes())
    used=bool(d.get('used') or d.get('complete') or d.get('reviews') or 'ALREADY_USED' in issues)
    state='NOT_ISSUED' if 'MISSING_PERMIT' in issues else 'UNKNOWN'
    if 'BOOT_MISMATCH' in issues:
        state='EXPIRED'
    elif 'INVALID_PERMIT' in issues:
        state='INVALID_PERMIT'
    if ticket is not None:
        check(isinstance(ticket,dict),'invalid ticket')
        result=pcb.validate(ticket,manifest)
        state=('ISSUED' if result=='VALID' else result)
        if ticket.get('boot')!=boot:
            state='EXPIRED'
    if (expired or 'BOOT_MISMATCH' in issues) and state=='ISSUED':
        state='EXPIRED'
    if used:
        state='USED'
    row=observation or {}
    volts=[row.get(k) for k in ('min_v','peak_v','off_v')]
    complete=(all(type(x) in (int,float) for x in volts) and row.get('rail')=='NORMAL'
              and row.get('source') and 4.8<=volts[0]<=volts[1]<=5.5 and abs(volts[2])<=0.1)
    evidence='REPORTED_IN_RANGE_UNREVIEWED' if complete else 'INCOMPLETE'
    if (row.get('rail')=='ABNORMAL' or row.get('event')=='7' or
        any(type(value) in (int,float) and violation(value) for value,violation in
            zip(volts,(lambda v:v<4.8,lambda v:v>5.5,lambda v:abs(v)>0.1)))):
        evidence='ABNORMAL'
    # New requests must satisfy the original R1 first-session conditions as well.
    eligible=(fresh and state=='NOT_ISSUED' and digital(req) and not used and not d['release'] and
              issues==['MISSING_PERMIT','ELECTRICAL_REVIEW_REQUIRED'])
    return dict(boot=boot,request_sha256=sha(path.read_bytes()),request='EXPIRED' if expired else ('CURRENT' if fresh else 'UNCONFIRMED'),
                digital='NORMAL' if digital(req) else 'HOLD',field=field,
                rail='UNKNOWN / no rail telemetry',dynamic_electrical=evidence,
                approval=decision,permit=state,original_issues=issues,
                explanation='Missing permit triggers manual review; no independent electrical fault code'
                if 'MISSING_PERMIT' in issues else 'See original issues',
                request_format_ready=eligible,observation=row,motion=row.get('motion','UNKNOWN'),
                next_action='HOLD')


def preflight(r1):
    check(os.name=='nt' and sys.stdin.isatty(),'explicit Windows window only')
    base=Path(os.environ['LOCALAPPDATA'])/'PetFeeder'
    audit=sorted(x for x in (base/'W3').iterdir() if x.is_dir())[-1]
    check(load(audit/'reset-requested.json')['target']=='ACT04' and
          load(audit/'readback.json')['app']==APP,'ACT04 recovery not established')
    check(not (r1/'permit.json').exists(),'use clean R1 extraction; retain old permits separately')
    for key,digest in load(ROOT/'RECOVERY_MANIFEST.json')['r1_files'].items():
        check(sha((r1/key).read_bytes())==digest,'original R1 required')
    before=set((r1/'logs').glob('*/review-request.zip'))
    check(input('00 approved, COM17 exclusive, B and servo disconnected. Type W3-PREFLIGHT > ')
          =='W3-PREFLIGHT','cancelled')
    rc=subprocess.run([sys.executable,'-E','-s','-B','bench.py','preflight'],
                      cwd=r1,timeout=120).returncode
    new=set((r1/'logs').glob('*/review-request.zip'))-before
    check(rc in (0,2) and len(new)==1,'no unique new request')
    path=new.pop()
    metadata=manifest()
    for old in audit.parent.glob('*/preflight-*.json'):
        if old.parent!=audit:
            metadata['retired_boots'].append(load(old)['result']['boot'])
    result=report(path,path,metadata,load(ROOT/'field.json'))
    record(audit/('preflight-'+path.parent.name+'.json'),
           dict(request=sha(path.read_bytes()),result=result))
    print(path)
    check(result['request_format_ready'],'stale boot, history or digital HOLD')
    print('NEW REQUEST ONLY | NO PERMISSION')


def main():
    ap=argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('request',type=Path,nargs='?')
    ap.add_argument('--decision',choices=['PENDING','REJECTED'],default='PENDING')
    for key in ('current','field','ticket','observed','save','preflight'):
        ap.add_argument('--'+key,type=Path)
    a=ap.parse_args()
    verify()
    if a.preflight:
        check(a.request is None and not any((a.current,a.field,a.ticket,a.observed,a.save)),
              'do not mix offline reporting with a device request')
        return preflight(a.preflight.resolve())
    check(a.request,'request ZIP required')
    result=report(a.request,a.current,manifest(),load(a.field or ROOT/'field.json'),
                  load(a.ticket) if a.ticket else None,load(a.observed) if a.observed else None,a.decision)
    if a.save:
        record(a.save,result)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    try:
        main()
    except (Exception,KeyboardInterrupt) as exc:
        sys.exit('HOLD '+str(exc))
