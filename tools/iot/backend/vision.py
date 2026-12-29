"""Read existing VIS02 offline events. Never infer a behavior from raw inputs."""
import json
from pathlib import Path

def read_events(path):
    rows = []
    with Path(path).open(encoding='utf-8-sig') as f:
        for line in f:
            if len(rows) >= 1000 or len(line) > 16384:
                raise ValueError('VIS02 file exceeds replay limits')
            r = json.loads(line)
            if (r.get('schema_version') != 'VIS02.offline.1'
                    or r.get('source') != 'SYNTHETIC_SCENARIO'
                    or r.get('behavior_source') != 'VIS02_RULE_A'):
                raise ValueError('Unsupported VIS02 event')
            def state(key):
                value = r.get(key+'_state')
                return value if r.get(key+'_valid') is True and value in ('EATING','NOT_EATING') else 'UNKNOWN'
            present = r.get('pet_present')
            rows.append(dict(data_source=r['source'], behavior_source=r['behavior_source'],
                             session_id=r['session_id'], boot_ms=r['timestamp'], frame=len(rows)+1,
                             pet_present=present if r.get('vision_valid') is True and type(present) is bool else None,
                             eating=state('rule_a') if r.get('behavior_valid') is True else 'UNKNOWN',
                             rule_b_state=state('rule_b')))
    if not rows:
        raise ValueError('Empty VIS02 event file')
    return rows
