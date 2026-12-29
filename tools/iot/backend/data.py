import json, os, math, time
from pathlib import Path
from datetime import datetime
from urllib.parse import urlencode
from http.client import HTTPSConnection
from .store import CN, now

ROWS = json.loads((Path(__file__).resolve().parents[1]/'fixtures/s14r.json').read_text())
START = time.monotonic()
FIELDS = {'bowl_weight_g':('bowl_weight_valid',-100000,100000),
          'hopper_weight_g':('hopper_weight_valid',-100000,100000),
          'temperature_c':('environment_valid',-45,130),
          'humidity_rh':('environment_valid',0,100)}
FLAGS = {'fault_active','vision_valid','environment_valid','bowl_weight_valid','hopper_weight_valid','pet_present'}

def query():
    args = urlencode(dict(product_id=os.environ['ONENET_PRODUCT_ID'],
                          device_name=os.environ['ONENET_DEVICE_NAME']))
    auth = os.environ['ONENET_AUTHORIZATION']
    conn = HTTPSConnection('iot-api.heclouds.com', timeout=5)
    try:
        conn.request('GET','/thingmodel/query-device-property?'+args,headers={'authorization':auth})
        r = conn.getresponse()
        if r.status != 200:
            raise ValueError
        payload = json.loads(r.read(262144))
        if payload['code'] != 0 or not isinstance(payload['data'],list):
            raise ValueError
        return payload['data']
    finally:
        conn.close()

def live(rows,t):
    values = {}
    for row in rows:
        k = row['identifier']
        if k not in FLAGS and k not in FIELDS:
            continue
        if row.get('time') is None or row.get('value') is None:
            continue
        stamp = int(row['time'])
        if stamp < 10**12 or stamp>t.timestamp()*1000+5000:
            continue
        if k not in values or stamp>values[k][0]:
            values[k]=(stamp,row['value'])
    stamp=max(v[0] for v in values.values())
    # Only pair validity flags with readings from the same timestamp.
    def flag(k):
        ts,v=values.get(k,(None,None))
        if ts==stamp:
            return {'true':True,'1':True,'false':False,'0':False}.get(str(v).lower())
    out=dict(timestamp=datetime.fromtimestamp(stamp/1000,CN).isoformat(),
             stale=t.timestamp()-stamp/1000>30,fault_active=flag('fault_active'),
             pet_present=flag('pet_present') if flag('vision_valid') else None)
    for k,(gate,lo,hi) in FIELDS.items():
        ts,v=values.get(k,(None,None))
        if ts==stamp and flag(gate) and type(v) in (int,float,str):
            n=float(v)
            if math.isfinite(n) and lo<=n<=hi:
                out[k]=n
    return out

def status(mode,store):
    t=now()
    out=dict(source=mode,schema_version=1,session_id=store.session,connection='UNKNOWN',
             timestamp=None,stale=True,units=dict(weight='g',temperature='°C',humidity='%RH'),
             fault_active=None,pet_present=None,eating='UNKNOWN',last_feed_at=None,
             last_actual_g=None,photo=None,actuator_available=False,manual_allowed=False,
             simulation_allowed=not store.fault,restriction='实机锁定，仅本地模拟' if not store.fault else '实机锁定，模拟故障中')
    out.update(dict.fromkeys(FIELDS))
    if mode=='LIVE':
        out.update(live(query(),now()))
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
    return out
