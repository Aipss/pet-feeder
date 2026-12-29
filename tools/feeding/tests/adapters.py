import sys
from bridge import *
from sim import Session,dump,Path,json
rows=[json.loads(x) for x in Path('fixtures/vision_events.jsonl').read_text().splitlines()]
answers=[vision(r) for r in rows]
assert answers==['candidate_only']*3+['absent','invalid','invalid']
dump('examples/B.json',dict(zip([r['scenario'] for r in rows],answers)))
print('PASS VIS01',answers)
c=dict(mode='SIMULATED',request_id='demo-17',session_id='sim1',target_g=20,source='MANUAL',created_at='2026-12-29T08:00:00+08:00',expires_at='2026-12-29T08:01:00+08:00')
plan=c|dict(source='SCHEDULE',schedule_id=8,scheduled_at=c['created_at'],request_id='timer-8-1')
ids={'demo-17':101,(8,c['created_at']):102}
def convert(r):return from_c(r,datetime.fromisoformat('2026-12-29T08:00:01+08:00'),40000,'sim1',ids)
dump('fixtures/C.json',[c,plan]);dump('examples/C.json',[convert(c),convert(plan)])
for r in (c,plan):
 s=Session('C');x=convert(r)
 assert s.batch([x])=='None' and s.batch([x])=='Duplicate'
 s.close()
for edit in [dict(mode='LIVE'),dict(target_g=21),dict(session_id='old'),dict(expires_at=c['created_at'])]:
 try:convert(c|edit)
 except ValueError:continue
 raise AssertionError(edit)
print('PASS C01 manual, schedule, retry, mode, target, session, expiry')
