import json
import threading
import tempfile
import unittest
import os
from datetime import datetime,timedelta
from unittest.mock import patch
from http.client import HTTPConnection
from backend.c07 import RemotePlans, checked, invoke, Handler, server
from backend.store import Store,CN

def ok(p):
    return dict(code=0, data=dict(ack_id=p['notice_id'],ack_rev=p['rev'],ack_next=p['next_utc'],
        result={'SYNC':'SYNCED','DUE':'ACTUATOR_LOCKED','PROBE':'PROBE_LOCKED'}[p['kind']]))

class C07(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path=os.path.join(self.dir.name,'c07.db')
        self.t=datetime(2026,12,31,23,58,59,tzinfo=CN)
        self.p=dict(time='23:59',target_g=12,enabled=True)
        self.start()

    def start(self):
        self.s=RemotePlans(self.path,'device',lambda:self.t,ok)
        self.addCleanup(self.s.db.close)

    def trigger(self):
        self.s.change(self.p)
        self.t+=timedelta(seconds=1)
        self.s.tick()

    def test_next_day_and_clear(self):
        s=self.s
        s.change(dict(self.p,time='00:00'))
        self.trigger()
        self.assertEqual(s.snapshot()['next_utc'],int(self.t.timestamp())+60)
        s.change(dict(self.p,enabled=False),1)
        self.assertEqual(s.snapshot()['next_utc'],int(self.t.timestamp())+86400)
        s.change(None,2,True)
        self.assertEqual(s.snapshot()['next_utc'],0)

    def test_sync_old_ack(self):
        def race(p):
            self.s.change(self.p)
            return ok(p)
        self.s.call=race
        self.s.sync()
        self.assertEqual(self.s.snapshot()['label'],'PENDING')
        self.s.call=ok
        self.s.sync()
        self.assertEqual(self.s.snapshot()['label'],'SYNCED')

    def test_reconnect(self):
        self.s.change(self.p)
        self.s.call=lambda p:dict(code=10421)
        self.s.sync()
        self.assertEqual(self.s.snapshot()['label'],'CLOUD_10421')
        self.s.call=ok
        self.s.sync()
        self.assertEqual(self.s.snapshot()['label'],'SYNCED')

    def test_persistent_once(self):
        self.trigger()
        self.s.tick()
        self.assertTrue(self.s.send_one())
        self.start()
        self.assertFalse(self.s.send_one())
        self.assertEqual([x['status'] for x in self.s.events()],['DEVICE_LOCKED'])
        self.assertEqual(self.s.plans()[0]['last']['mode'],'LIVE_LOCKED')

    def test_ambiguous_crash(self):
        self.trigger()
        self.s.call=lambda p: (_ for _ in ()).throw(SystemExit())
        with self.assertRaises(SystemExit): self.s.send_one()
        self.start()
        self.assertEqual(self.s.events()[0]['status'],'NO_REPLY')
        self.assertFalse(self.s.send_one())

    def test_expired(self):
        self.trigger()
        self.t+=timedelta(seconds=30)
        self.s.send_one()
        self.assertEqual(self.s.events()[0]['status'],'EXPIRED')

    def test_cancel(self):
        self.trigger()
        self.s.change(None,1,True)
        self.s.send_one()
        self.assertEqual(self.s.events()[0]['status'],'CANCELLED')

    def test_no_false_ack(self):
        p=dict(kind='DUE',notice_id='a',rev=1,next_utc=0)
        for field,v in [('ack_id','b'),('ack_rev',True),('ack_next',1),('result','SYNCED')]:
            d=ok(p)
            d['data'][field]=v
            self.assertNotEqual(checked(lambda x:d,p),'ACTUATOR_LOCKED')
        for d in [{},{'code':0},{'code':403},{'code':0,'data':None}]:
            self.assertNotEqual(checked(lambda x:d,p),'ACTUATOR_LOCKED')
        self.trigger()
        self.s.call=lambda p: (_ for _ in ()).throw(TimeoutError())
        self.s.send_one()
        self.assertEqual(self.s.events()[0]['status'],'NO_REPLY')

    def test_db_binding(self):
        with self.assertRaises(ValueError): RemotePlans(self.path,'other')
        path=self.path+'.sim'
        store=Store(path)
        store.change(self.p)
        store.db.close()
        with self.assertRaises(ValueError): RemotePlans(path,'device')

    def test_fixed_service(self):
        with patch('backend.c07.cloud.config',return_value=('product_id=P&device_name=D','dummy')),patch('backend.c07.HTTPSConnection') as conn:
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=b'{"code":0}'
            invoke({'kind':'PROBE'})
            args=conn.return_value.request.call_args.args
            self.assertEqual(args[:2],('POST','/thingmodel/call-service'))
            self.assertEqual(json.loads(args[2])['identifier'],'schedule_notice')

    def test_http(self):
        with server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as http:
            http.mode,http.store='LIVE',self.s
            threading.Thread(target=http.serve_forever,daemon=True).start()
            try:
                def req(path,method='GET',extra=None):
                    c=HTTPConnection(*http.server_address,timeout=3)
                    headers={'Host':'127.0.0.1:8768','X-Pet':'1'}
                    headers.update(extra or {})
                    c.request(method,'/api/'+path,json.dumps(self.p),headers)
                    r=c.getresponse()
                    status,data=r.status,json.loads(r.read())
                    c.close()
                    return status,data
                self.assertEqual(req('schedules','POST')[0],403)
                self.assertEqual(req('c07/schedules','POST',{'X-C07':'LIVE_LOCKED'})[0],200)
                self.assertEqual(req('feed','POST',{'X-C07':'LIVE_LOCKED'})[0],403)
                self.assertEqual(len(req('c07/plans')[1]['rows']),1)
            finally:
                http.shutdown()

    def test_model_read_only(self):
        from backend.c07 import inspect_model
        from pathlib import Path
        sample=json.loads((Path(__file__).resolve().parents[1]/'backend/schedule_notice.json').read_text())
        with patch('backend.c07.cloud.config',return_value=('product_id=P&device_name=D','dummy')),patch('backend.c07.HTTPSConnection') as conn:
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps({'code':0,'data':{'services':[sample]}}).encode()
            inspect_model()
            self.assertEqual(conn.return_value.request.call_args.args[:2],('GET','/thingmodel/query-thing-model?product_id=P'))

    def test_two_same_minute(self):
        self.s.change(self.p)
        self.trigger()
        self.s.tick()
        self.assertTrue(self.s.send_one())
        self.assertTrue(self.s.send_one())
        self.assertFalse(self.s.send_one())
        self.assertEqual(len(set(x['notice_id'] for x in self.s.events())),2)
