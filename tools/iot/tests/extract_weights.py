"""Extract a small numeric-only replay, never include raw ADC or identifiers."""
import csv,json,sys
from pathlib import Path

def extract(path):
    with open(path,encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    result=[]
    for i,r in enumerate(rows):
        item=dict(pair=i+1,boot_ms=int(r['h_ms']),synchronized=r['ok']=='True')
        for key,p in [('hopper','h_'),('bowl','b_')]:
            def num(k):
                return int(float(r[p+k]))
            good=r[p+'valid']=='True'
            item[key]=dict(weight_g=float(r[p+'weight_g']) if good else None,
                           valid=good,stable=bool(num('stable')),calibrated=bool(num('calibrated')),
                           revision=num('calibration_revision'),sample_ms=num('sample_time_ms'),
                           fault_count=num('fault'))
        result.append(item)
    return result

if __name__=='__main__':
    rows=extract(sys.argv[1])
    assert len(rows)==1353
    sample=rows[64:70]+[next(r for r in rows if not r['bowl']['valid'])]+rows[-3:]
    Path('fixtures/weights.json').write_text(json.dumps(sample,indent=2)+'\n')
