"""One JSONL file per experiment. Count cohorts by PLAN time, not reply time."""
import json, argparse

def report(rows,start=None,end=None):
    first=last=None
    plans={}
    replies={}
    for row in rows:
        if row['type'] not in ('STAT','PLAN','MSG'):continue
        boot=row['boot_id']
        if row['type']=='STAT':
            if (start is not None and row['ms']<start) or (end is not None and row['ms']>end):continue
            if first is None:first=row
            if first['boot_id']!=boot or (last and last['ms']>row['ms']):raise ValueError('split at reboot')
            last=row
        elif row['type']=='PLAN':
            plans[(boot,row['id'])]=row
        elif row['stage']=='REPLY' and row['code']==200:
            replies.setdefault((boot,row['id']),row['ms'])
    if not first or last['ms']==first['ms']:raise ValueError('need two STAT boundaries')
    # Each STAT is emitted after that loop's report, so the interval is (first,last].
    d={k:(last[k]-first[k])%2**32 for k in 'ps pt pc es et ec retry fail timeout dup late other disc reset_due'.split()}
    cohort={k for k,p in plans.items() if k[0]==first['boot_id'] and first['ms']<p['now']<=last['ms']}
    periodic={k for k in cohort if plans[k]['reason']=='PERIODIC'}
    ok=len(periodic & replies.keys())
    complete=(len(cohort)==d['pt']+d['et']+d['fail'] and ok<=d['pt']<=d['ps'])
    return dict(boot_id=first['boot_id'],begin_exclusive=first['ms'],end_inclusive=last['ms'],
        counters=d,observed_periodic_confirmed=ok,plan_coverage=complete,
        observed_rate=ok/d['ps'] if d['ps'] and complete else None,
        note='Observed only. Check USB loss and 8s ACK tail. pc/ec count confirmations by arrival.')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('file')
    p.add_argument('--start',type=int)
    p.add_argument('--end',type=int)
    a=p.parse_args()
    with open(a.file,encoding='utf-8-sig') as f:
        print(json.dumps(report(map(json.loads,f),a.start,a.end),indent=2))
