"""Fixture translators only. Never invoke an HTTP client."""
from datetime import datetime
from sim import request
def vision(event):
 if event.get('schema_version')!='VIS01.offline.1' or event.get('source')!='SYNTHETIC_FIXTURE':return 'unsupported'
 age=event.get('freshness_ms')
 if event.get('valid') is not True or type(age)!=int or not 0<=age<2000:return 'invalid'
 return 'candidate_only' if event.get('presence')=='PRESENT' and event.get('pet_present') is True else 'absent'
def from_c(row,now,mono,session,ids):
 if row.get('mode')!='SIMULATED' or row.get('session_id')!=session:raise ValueError('sandbox session')
 created=datetime.fromisoformat(row['created_at']);expiry=datetime.fromisoformat(row['expires_at'])
 age=(now-created).total_seconds()
 if not (0<=age<30 and now<expiry and (expiry-created).total_seconds()<=120):raise ValueError('expired')
 src={'MANUAL':2,'SCHEDULE':3}[row['source']]
 ident=row['request_id']
 if src==3:ident=(row['schedule_id'],row['scheduled_at'])
 if ident not in ids or type(row['target_g'])!=int or not 5<=row['target_g']<=20:raise ValueError('unmapped or out of range')
 return request(src,ids[ident],target_g=row['target_g'],timestamp=mono-int(age*1000),session_id=session)
