"""Offline W1 archive audit. Never extract frames or read devices."""
import base64
import csv
import hashlib
import io
import itertools
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'demo01'))
from data import Decoder,D1


def save(path,rows):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    z=zipfile.ZipFile(path)
    sums=dict(line.split('  ',1)[::-1] for line in z.read('SHA256SUMS').decode('utf-8-sig').splitlines())
    assert len(z.namelist())==len(sums)+1 and z.testzip() is None
    for name,sha in sums.items():
        assert hashlib.sha256(z.read(name)).hexdigest()==sha
    print('manifest',len(sums),'CRC',len(z.namelist()))
    def table(name):
        return list(csv.DictReader(io.StringIO(z.read(name+'.csv').decode('utf-8-sig'))))
    def logs(name):
        return list(map(json.loads,z.read(name+'.jsonl').splitlines()))
    t=logs('telemetry')
    inp=logs('input')
    raw=z.read('raw.bin')
    assert b''.join(base64.b64decode(x) for _,kind,x in inp if kind=='bytes')==raw
    assert all(a[0]<=b[0] for a,b in zip(inp,inp[1:]))
    dec=Decoder()
    photos={int(x.split('_')[1]):x for x in sums if x.endswith('.jpg')}
    chunks=reports=complete=0
    parts={}
    for line in raw.splitlines():
        if not line: continue
        s=line.decode('ascii')
        assert s.startswith(('@J ','@D1 '))
        if s.startswith('@J '):
            chunks+=1
            _,fid,p,n,hexdata=s.split()
            fid,p,n=map(int,(fid,p,n))
            assert p==parts.get(fid,(0,0,0))[0]
            parts[fid]=(p+len(hexdata)//2,n,reports-1)
            dec.feed(s,0)
            if dec.photo:
                key,_,buf=dec.photo
                assert z.read(photos.pop(key))==buf
                complete+=1
                del parts[key]
                dec.photo=None
        else:
            assert dec.feed(s,0)
            assert all(t[reports][k]==dec.d[k] for k in D1)
            reports+=1
    assert not photos and not dec.bad and reports==len(t)
    print('JPEG',chunks,complete,'partial',parts)
    pairs=table('pairs')
    assert len(pairs)==len(t)
    for j,(x,p) in enumerate(zip(t,pairs)):
        assert x['session_id']==path.stem and x['source']=='FIELD'
        assert (x['hrev'],x['brev'])==(7,12)
        assert all(p[k]==('' if x[k] is None else str(x[k])) for k in p)
        if j:assert x['ms']>t[j-1]['ms'] and x['sec']>=t[j-1]['sec'] and x['drops']>=t[j-1]['drops']
        for k in 'hb':
            stamp=k+'ms'
            ok=bool(x[k] is not None and x[k+'v'] and x[k+'c'] and 0<=x['ms']-x[stamp]<=750 and
                    (not j or x[stamp]>t[j-1][stamp]))
            assert ok==x[k+'_ok']
        valid=x['h_ok'] and x['b_ok'] and abs(x['hms']-x['bms'])<=250
        assert valid==x['valid'] and bool(valid and x['hs'] and x['bs'])==x['stable']
        x['idx']=j
    return t,table,logs,parts


def audit(t,parts,out):
    intervals=[]
    for a,b in zip(t,t[1:]):
        intervals.append(dict(index=a['idx'],left=a['segment'],right=b['segment'],start_ms=a['ms'],
                              end_ms=b['ms'],dt_ms=b['ms']-a['ms'],delta=b['drops']-a['drops']))
    save(out/'drops_intervals.csv',intervals)
    segments=[]
    for k,(label,group) in enumerate(itertools.groupby(t,key=lambda x:x['segment'])):
        g=list(group)
        a,b=g[0],g[-1]
        gaps=intervals[a['idx']:b['idx']]
        edge=intervals[a['idx']-1] if k else None
        partial=sum(a['idx']<=idx<=b['idx'] for _,_,idx in parts.values())
        delta=b['drops']-a['drops']
        segments.append(dict(group=k,segment=label,first_s=a['sec'],last_s=b['sec'],reports=len(g),
             start=a['drops'],end=b['drops'],drops=delta,max_ms=max(x['dt_ms'] for x in gaps),
             gap_gt750=sum(x['dt_ms']>750 for x in gaps),confirmed_missing_D1='unknown' if delta else 'none observed',
             incomplete_J=partial,unattributed_exact=delta,edge_drops=edge['delta'] if edge else 0,
             edge_dt_ms=edge['dt_ms'] if edge else 0))
    save(out/'drops.csv',segments)
    assert sum(x['drops']+x['edge_drops'] for x in segments)==t[-1]['drops']-t[0]['drops']
    print('drops',t[0]['drops'],t[-1]['drops'],[x for x in intervals if x['delta'] or x['dt_ms']>750])


if __name__=='__main__':
    data,_,_,parts=read(Path(sys.argv[1]))
    audit(data,parts,Path(sys.argv[2]))
