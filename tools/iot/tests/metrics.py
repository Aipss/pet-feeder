"""Extract only numeric fields from the known S14R boot."""
import re, json, csv, sys, hashlib
from pathlib import Path

def match(rows):
    sent, accepted, replies = {}, set(), set()
    retry = duplicate = unmatched = 0
    for session, kind, mid, op, code in rows:
        key = session, kind, mid
        if op == 'send':
            retry += key in sent
            sent[key] = True
        elif op == 'reply':
            if key not in sent:
                unmatched += 1
            elif key in replies:
                duplicate += 1
            else:
                replies.add(key)
                if code == 200:
                    accepted.add(key)
    return len(sent), len(accepted), retry, duplicate, unmatched

def extract(p):
    data = Path(p).read_bytes()
    assert hashlib.sha256(data).hexdigest() == 'f0c70c66ce0286b32d227c232d63c2e886bac35b8244cf9e3780700be7323717'
    rows = []
    for n,line in enumerate(data.decode(errors='replace').split('\n'),1):
        m = re.search(r'I \((\d+)\) (onenet|vision): (.*)',line)
        if m:
            row = dict(line=n,ms=int(m[1]),kind=m[2])
            for k,v in re.findall(r'(\w+)=(\d+)',m[3]):
                if k in 'attempted submitted accepted pending rejected timeout frame valid presence phase error'.split():
                    row[k] = int(v)
            if 'attempted' in row or 'frame' in row:
                rows.append(row)
    return rows

def metrics(rows):
    samples = [r for r in rows if r.get('attempted')]
    a,b = samples[0],samples[-1]
    assert all(x['attempted']<=y['attempted'] for x,y in zip(samples,samples[1:]))
    return dict(source='HISTORICAL_REAL',session_id='S14R-2132212',elf='b1d9cc34d',
        start_boot_ms=a['ms'],end_boot_ms=b['ms'],wall_start=None,wall_end=None,
        logical_inferred=b['attempted'],submitted=b['submitted'],wire_sends=None,
        accepted_inferred=b['accepted'],rejected=b['rejected'],timeouts=b['timeout'],
        pending=b['pending'],failed=b['attempted']-b['accepted']-b['pending'],
        application_retries_inferred=0,transport_retries=None,duplicates=None,unmatched=None,
        latency_ms=None,percent=100*b['accepted']/b['attempted'],per_id_verified=False)

if __name__=='__main__':
    f=Path('fixtures/s14r.json')
    if len(sys.argv)>1:
        f.write_text(json.dumps(extract(sys.argv[1]),indent=2))
    result=metrics(json.loads(f.read_text()))
    Path('upload_metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    with open('upload_metrics.csv','w',newline='') as out:
        w=csv.DictWriter(out,result,lineterminator='\n')
        w.writeheader()
        w.writerow(result)
