import json, threading, tempfile, unittest, os
from http.client import HTTPConnection
from unittest.mock import patch
from backend.store import Store, CN, datetime, timedelta
from backend import data, server
from tests.metrics import match, metrics

class Checks(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2026,12,29,7,59,tzinfo=CN)
        self.s=Store(':memory:',lambda:self.t)
        self.addCleanup(self.s.db.close)
        self.p=dict(time='08:00',target_g=20,enabled=True)
        self.r=dict(request_id='demo',mode='SIMULATED',target_g=20,
                    expires_at=(self.t+timedelta(seconds=60)).isoformat())

    def test_counters(self):
        m=metrics(data.ROWS)
        self.assertEqual((m['submitted'],m['accepted_inferred'],m['percent']),(12,12,100))
        self.assertIsNone(m['duplicates'])
        self.assertEqual(len([r for r in data.ROWS if 'frame' in r]),20)

    def test_reply(self):
        rows=[('a','p',1,'send',0),('a','p',1,'puback',200),('a','p',1,'send',0),
              ('a','e',1,'reply',200),('a','p',1,'reply',200),('a','p',1,'reply',200),
              ('b','p',1,'send',0),('b','p',1,'reply',403)]
        self.assertEqual(match(rows),(2,1,1,1,1))

    def test_replay(self):
        r=data.status('REPLAY',self.s)
        self.assertEqual((r['source'],r['connection'],r['pet_present']),('REPLAY','UNKNOWN',False))
        self.assertTrue(r['stale'])
        self.assertIsNone(r['hopper_weight_g'])
        self.assertIsNone(r['timestamp'])

    def test_mock(self):
        r=data.status('MOCK',self.s)
        self.assertEqual((r['source'],r['eating'],r['connection']),('MOCK','UNKNOWN','UNKNOWN'))
        self.assertFalse(r['manual_allowed'])
        self.assertIsNone(r['last_actual_g'])

    def test_live_mapping(self):
        ts=int(self.t.timestamp()*1000)
        rows=[dict(identifier=k,value=v,time=ts) for k,v in
              [('bowl_weight_valid','true'),('bowl_weight_g','0'),('pet_present','true'),
               ('hopper_weight_valid',True),('hopper_weight_g',17)]]
        rows[-1]['time']-=1000
        out=data.live(rows,self.t+timedelta(seconds=31))
        self.assertTrue(out['stale'])
        self.assertEqual(out['bowl_weight_g'],0)
        self.assertIsNone(out['pet_present'])
        self.assertNotIn('hopper_weight_g',out)

    def test_audit(self):
        a=self.s.feed(self.r)
        self.assertEqual(a['status'],'ACCEPTED_SIMULATED')
        self.assertEqual(self.s.feed(dict(self.r,target_g=30)),a)
        self.assertEqual(self.s.events(),[a])
        self.t+=timedelta(days=7)
        self.assertFalse(self.s.events(True))

    def test_wechat_utc(self):
        r=self.s.feed(dict(self.r,expires_at='2026-12-29T00:00:00.000Z'))
        self.assertEqual(r['status'],'ACCEPTED_SIMULATED')

    def test_expire(self):
        self.t+=timedelta(seconds=60)
        self.assertEqual(self.s.feed(self.r)['status'],'EXPIRED')

    def test_invalid(self):
        for i,g in enumerate([4,51,True,9.1,'20',None]):
            self.assertEqual(self.s.feed(dict(self.r,request_id=str(i),target_g=g))['status'],'REJECTED')
            with self.assertRaises(ValueError):
                self.s.change(dict(self.p,target_g=g))
        with self.assertRaises(ValueError):
            self.s.change(dict(self.p,time='24:00'))

    def test_lock(self):
        self.assertEqual(self.s.feed(dict(self.r,mode='REAL'))['status'],'REJECTED')
        self.s.fault=True
        self.assertEqual(self.s.feed(dict(self.r,request_id='x'))['status'],'REJECTED')

    def test_failure(self):
        with patch.object(self.s.adapter,'decide',side_effect=RuntimeError()):
            self.assertEqual(self.s.feed(self.r)['status'],'FAILED')

    def test_schedule(self):
        s=self.s
        s.change(self.p)
        s.change(dict(self.p,time='19:00'))
        s.change(self.p)
        s.change({},3,True)
        s.change(dict(self.p,enabled=False),1)
        self.assertIsNone(s.plans()[0]['next'])
        self.t=self.t.replace(hour=8,minute=0)
        s.tick()
        self.assertFalse(s.events())
        s.change(dict(self.p,time='08:01'),1)
        self.assertIn('08:01',s.plans()[0]['next'])
        self.t=self.t.replace(minute=1,second=12)
        s.tick()
        s.tick()
        self.assertEqual(s.plans()[0]['last']['delay_s'],12)
        self.t=self.t.replace(hour=19,minute=0)
        s.tick()
        self.t+=timedelta(days=1)
        s.tick()
        self.assertEqual(len(s.events()),3)

    def test_cutoff(self):
        self.s.change(self.p)
        self.t+=timedelta(minutes=2)
        self.s.tick()
        self.assertFalse(self.s.events())
        self.s.change(dict(self.p,time='08:00'),1)
        self.t-=timedelta(seconds=10)
        self.s.tick()
        self.assertFalse(self.s.events())

    def test_restart(self):
        with tempfile.TemporaryDirectory() as d:
            db=os.path.join(d,'tmp.db')
            for i in range(3):
                s=Store(db,lambda:self.t,window=15)
                if i==0:
                    s.change(self.p)
                    self.t+=timedelta(seconds=74)
                else:
                    s.tick()
                    self.assertEqual(len(s.events()),1)
                s.db.close()

    def test_http(self):
        h=server.make(('127.0.0.1',0),'REPLAY',self.s)
        th=threading.Thread(target=h.serve_forever,daemon=True)
        th.start()
        self.addCleanup(h.server_close)
        self.addCleanup(h.shutdown)
        def req(path,method='GET',body=None,code=200):
            c=HTTPConnection(*h.server_address,timeout=3)
            c.request(method,path,json.dumps(body),{'X-Pet':'1'})
            r=c.getresponse()
            obj=json.loads(r.read())
            c.close()
            self.assertEqual(r.status,code)
            return obj
        self.assertTrue(req('/health')['simulation_only'])
        self.assertEqual(req('/api/status')['source'],'REPLAY')
        req('/api/schedules','POST',self.p)
        req('/api/schedules/1','PUT',self.p)
        self.assertEqual(len(req('/api/schedules')),1)
        req('/api/schedules/1','DELETE')
        req('/api/feed','POST',self.r)
        self.assertEqual(req('/api/events')[0],req('/api/requests/demo'))
        self.assertEqual(len(req('/api/history')['days']),7)
        req('/api/feed','POST',{},400)
        req('/api/feed','POST',{'request_id':'bad'},400)
        req('/api/requests/missing',code=404)
        h.mode='MOCK'
        self.assertEqual(req('/api/status')['source'],'MOCK')
        h.mode='LIVE'
        with patch.object(data,'query',side_effect=TimeoutError('redact-me')):
            out=req('/api/status',code=502)
            self.assertNotIn('redact-me',str(out))
            self.assertEqual(out['source'],'LIVE')
