from backend.store import Store,now,timedelta
import time,json
s=Store(':memory:')
start=now()
d=(start+timedelta(seconds=63)).replace(second=0,microsecond=0)
s.change(dict(time=d.strftime('%H:%M'),target_g=20,enabled=True))
deadline=time.monotonic()+70
while time.monotonic()<deadline:
    s.tick()
    if s.events():
        e=s.events()[0]
        print(json.dumps(dict(start=start.isoformat(),event=e),indent=2))
        assert e['status']=='ACCEPTED_SIMULATED' and 0<=e['delay_s']<=60
        break
    time.sleep(0.5)
else:
    raise TimeoutError
