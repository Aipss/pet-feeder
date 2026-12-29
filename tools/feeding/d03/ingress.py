"""Synthetic event translation only. One owner supplies stable mappings and visit epochs."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tests'))
from bridge import from_c
from sim import priority, sources


def ordered(batch):
    return sorted(batch, key=lambda r: (priority.index(sources.index(r['source'])), r['request_id']))


def translate(event, session, now, ids):
    if event.get('status') != 'ACCEPTED_SIMULATED':
        raise ValueError('not accepted by sandbox')
    e = dict(event)
    if e['source'] == 'SCHEDULE':
        time = datetime.fromisoformat(e['scheduled_at'])
        if not time.tzinfo or not e['schedule_id']:
            raise ValueError('missing occurrence')
        e['scheduled_at'] = time.astimezone(timezone.utc).isoformat()
    req = from_c(e, now, 40000, session, ids)
    key = [e['source'], e['target_g'], e['session_id'],
           e['request_id'] if e['source']=='MANUAL' else [e['schedule_id'], e['scheduled_at']]]
    payload = sha256(json.dumps(key, separators=(',', ':')).encode()).hexdigest()
    return req['request_id'], sources.index(req['source']), req['target_g'], payload


class Visit:
    """Opt-in fixture, consume even when busy. B already computed Rule A."""
    def __init__(self, enabled=False):
        self.enabled = enabled
        self.seen = set()

    def take(self, event, busy):
        if not self.enabled or not event.get('visit_id') or event.get('source')!='SIMULATION':
            return False
        key = event['visit_id']
        if key in self.seen or event.get('valid') is not True or not 0<=event['age_ms']<2000:
            return False
        if busy:
            self.seen.add(key)
            return False
        if event['presence']=='PRESENT' and event['rule_a_valid'] is True and event['rule_a_state']=='Eating':
            self.seen.add(key)
            return True
        return False


def from_vis04(row, visit):
    if row['source']!='SYNTHETIC' or row['behavior_source']!='MINIMAL':
        raise ValueError('VIS04 fixture only')
    return dict(source='SIMULATION',visit_id=visit,age_ms=row['behavior_age_ms'],
                valid=all(row[k] is True for k in ('vision_valid','behavior_valid','bowl_weight_valid')),
                presence='PRESENT' if row['pet_present'] is True else 'UNKNOWN',
                rule_a_valid=row['behavior_valid'],rule_a_state='Eating' if row['eating_state']=='EATING' else 'Unknown',
                rule_b_state=row['rule_b_state'])
