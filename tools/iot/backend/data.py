import json, math, time
from pathlib import Path
from datetime import datetime
from .cloud import query, CloudError
from .store import CN, now, CAPABILITIES

ROWS = json.loads((Path(__file__).resolve().parents[1]/'fixtures/s14r.json').read_text())
WEIGHTS = json.loads((Path(__file__).resolve().parents[1]/'fixtures/weights.json').read_text())
START = time.monotonic()
FIELDS = {'bowl_weight_g':('bowl_weight_valid',-100000,100000),
          'hopper_weight_g':('hopper_weight_valid',-100000,100000),
          'temperature_c':('environment_valid',-45,130),
          'humidity_rh':('environment_valid',0,100)}
FLAGS = {'fault_active','vision_valid','environment_valid','bowl_weight_valid','hopper_weight_valid','pet_present'}

def live(rows,t):
    values={}
    ambiguous=set()
    for row in rows:
        k=row.get('identifier')
        if k not in FLAGS and k not in FIELDS:
            continue
        try:
            raw=row.get('time')
            if type(raw) not in (str,int) or not str(raw).isascii() or not str(raw).isdigit():
                raise ValueError
            stamp=int(raw)
        except (ValueError,TypeError,OverflowError):
            ambiguous.add(k)
            continue
        if stamp<10**12 or stamp>t.timestamp()*1000+5000:
            ambiguous.add(k)
            continue
        if k not in values or stamp>values[k][0]:
            values[k]=(stamp,row.get('value'))
        elif stamp==values[k][0] and str(row.get('value'))!=str(values[k][1]):
            values[k]=(stamp,None)
    if not values:
        raise CloudError('NO_SAMPLE')

    def iso(ms):
        return datetime.fromtimestamp(ms/1000,CN).isoformat()
    def flag(k):
        if k in ambiguous:
            return None
        v=values.get(k,(0,None))[1]
        return {'true':True,'1':True,'false':False,'0':False}.get(str(v).lower())
    def paired(k,gate):
        return k not in ambiguous and gate in values and flag(gate) and values[gate][0]==values[k][0]

    stamps={k:iso(v[0]) for k,v in values.items()}
    stale={k:t.timestamp()-v[0]/1000>30 for k,v in values.items()}
    # Unrelated old properties must not mark a fresh scale pair stale.
    gates=('hopper_weight_valid','bowl_weight_valid')
    core=[stale[k] for k in gates if k in values]
    out=dict(timestamp=iso(max(v[0] for v in values.values())),reported_at=stamps,
             stale=any(core) if core else any(stale.values()),field_stale=stale,fault_active=flag('fault_active'),
             reported_flags={k:flag(k) for k in FLAGS if k in values},
             pet_present=flag('pet_present') if 'pet_present' in values
                         and paired('pet_present','vision_valid') else None)
    for k,(gate,lo,hi) in FIELDS.items():
        if k not in values or not paired(k,gate):
            continue
        v=values[k][1]
        if type(v) in (int,float,str):
            try:
                n=float(v)
            except (ValueError,OverflowError):
                continue
            if math.isfinite(n) and lo<=n<=hi:
                out[k]=n
    return out

def replay_rows(store):
    return getattr(store,'vision',None) or (WEIGHTS if getattr(store,'weights',False) else ROWS)

def status(mode,store):
    t=now()
    out=dict(source=mode,schema_version=1,capabilities=CAPABILITIES.copy(),session_id=store.session,connection='UNKNOWN',
             timestamp=None,stale=True,units=dict(weight='g',temperature='°C',humidity='%RH'),
             fault_active=None,pet_present=None,eating='UNKNOWN',last_feed_at=None,
             last_actual_g=None,photo=None,actuator_available=False,manual_allowed=False,
             simulation_allowed=not store.fault,restriction='实机锁定，仅本地模拟' if not store.fault else '实机锁定，模拟故障中')
    out.update(dict.fromkeys(FIELDS))
    if mode=='LIVE':
        out.update(live(query(),now()))
    elif mode=='REPLAY' and getattr(store,'vision',None):
        out.update(store.vision[int((time.monotonic()-START)/5)%len(store.vision)])
    elif mode=='REPLAY' and getattr(store,'weights',False):
        f=WEIGHTS[int((time.monotonic()-START)/5)%len(WEIGHTS)]
        out.update(session_id='D01-225210',data_source='D01_REAL_HISTORY',
                   boot_ms=f['boot_ms'],frame=f['pair'],weights=f,accepted=None,submitted=None)
        for k in ('hopper','bowl'):
            if f['synchronized'] and f[k]['valid']:
                out[k+'_weight_g']=f[k]['weight_g']
    elif mode=='REPLAY':
        frames=[r for r in ROWS if r['kind']=='vision']
        f=frames[int((time.monotonic()-START)/5)%len(frames)]
        counter=[r for r in ROWS if r['kind']=='onenet' and r['ms']<=f['ms']][-1]
        out.update(session_id='S14R-2132212',boot_ms=f['ms'],frame=f['frame'],
                   accepted=counter['accepted'],submitted=counter['submitted'],
                   pet_present={1:False,2:True}.get(f['presence']) if f['valid'] else None)
    elif mode=='MOCK':
        out.update(timestamp=t.isoformat(),stale=False,hopper_weight_g=835,
                   bowl_weight_g=16.5,temperature_c=23.8,humidity_rh=51,
                   pet_present=True,fault_active=store.fault)
    else:
        raise ValueError
    out['valid']={k:out[k] is not None for k in [*FIELDS,'pet_present','fault_active','last_actual_g']}
    if mode=='LIVE':
        for k in ('hopper_weight_g','bowl_weight_g'):
            if out['field_stale'].get(k,True):
                out['valid'][k]=False  # retain a matched historical value only for audit
    return out
