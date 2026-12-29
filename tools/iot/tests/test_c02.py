import json,os,threading,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from unittest.mock import patch
from backend import cloud,data,server
from backend.store import Store,now,timedelta
from backend.d01 import Host

class Live(unittest.TestCase):
    def test_shapes(self):
        for obj in [[],{'list':[]}]:
            self.assertEqual(cloud.unpack(200,dict(code=0,data=obj)),[])
        for obj in [None,{},dict(code=0,data='bad')]:
            with self.assertRaisesRegex(cloud.CloudError,'FORMAT'):
                cloud.unpack(200,obj)

    def test_errors(self):
        for code,name in [(10403,'AUTH'),(10408,'PRODUCT'),(10410,'DEVICE'),
                          (10421,'OFFLINE'),(10001,'PARAMETER'),(10500,'SERVICE')]:
            with self.assertRaisesRegex(cloud.CloudError,name):
                cloud.unpack(200,dict(code=code))
        for status,name in [(403,'FORBIDDEN'),(429,'RATE_LIMIT'),(503,'SERVICE')]:
            with self.assertRaisesRegex(cloud.CloudError,name):
                cloud.unpack(status,None)

    def test_auth(self):
        with patch.dict(os.environ,ONENET_PRODUCT_ID='fixture',ONENET_DEVICE_NAME='test'):
            for expiry,product,reason in [(1,'fixture','EXPIRED'),(4102444800,'other','SCOPE')]:
                os.environ['ONENET_AUTHORIZATION']=cloud.product_auth(product,'YQ==',expiry)
                with self.assertRaisesRegex(cloud.CloudError,reason):
                    cloud.config()

    def test_get(self):
        with patch.object(cloud,'config',return_value=('product_id=a&device_name=b','test')),\
             patch.object(cloud,'HTTPSConnection') as conn:
            c=conn.return_value
            c.getresponse.return_value.status=200
            c.getresponse.return_value.read.return_value=b'{"code":0,"data":{"list":[]}}'
            self.assertEqual(cloud.fetch(),[])
            c.request.assert_called_once_with('GET','/thingmodel/query-device-property?product_id=a&device_name=b',
                                              headers={'Authorization':'test'})
            c.request.side_effect=TimeoutError
            with self.assertRaisesRegex(cloud.CloudError,'TIMEOUT'):
                cloud.fetch()

    def test_concurrent(self):
        for result in [[],cloud.CloudError('RATE_LIMIT')]:
            cache=cloud.Cache()
            def read(i):
                try:return cache.read()
                except cloud.CloudError as e:return str(e)
            with patch.object(cloud,'fetch',side_effect=[result]) as fetch,ThreadPoolExecutor(8) as pool:
                self.assertEqual(list(pool.map(read,range(24))),[[] if result==[] else 'RATE_LIMIT']*24)
                self.assertEqual(fetch.call_count,1)

    def test_partial(self):
        t=now()
        def row(k,v,age):
            return dict(identifier=k,value=v,time=str(int((t.timestamp()-age)*1000)))
        rows=[row('bowl_weight_g','0',45),row('bowl_weight_valid','true',45),
              row('vision_valid',1,5),row('pet_present','false',5),
              row('hopper_weight_g',12,31),row('hopper_weight_valid',True,2),
              row('temperature_c','nan',1),row('environment_valid','1',1)]
        s=Store(':memory:')
        self.addCleanup(s.db.close)
        with patch.object(data,'query',return_value=rows):
            r=data.status('LIVE',s)
        self.assertEqual((r['source'],r['connection'],r['stale']),('LIVE','UNKNOWN',True))
        self.assertEqual(r['bowl_weight_g'],0)
        self.assertIs(r['pet_present'],False)
        self.assertIsNone(r['temperature_c'])
        self.assertIsNone(r['hopper_weight_g'])
        self.assertTrue(r['field_stale']['bowl_weight_g'])
        self.assertNotEqual(r['reported_at']['bowl_weight_g'],r['timestamp'])
        self.assertEqual(r['eating'],'UNKNOWN')

    def test_weights(self):
        self.assertEqual(len(data.WEIGHTS),10)
        self.assertTrue(any(not x['synchronized'] for x in data.WEIGHTS))
        for pair in data.WEIGHTS:
            with patch.object(data,'WEIGHTS',[pair]):
                r=data.status('REPLAY',type('S',(),dict(session='test',fault=False,weights=True))())
            self.assertEqual(r['data_source'],'D01_REAL_HISTORY')
            self.assertTrue(r['stale'])
            self.assertIsNone(r['pet_present'])
            if not pair['synchronized']:
                self.assertIsNone(r['bowl_weight_g'])

@unittest.skipUnless(os.getenv('D01_HOST'),'requires isolated D01 host')
class Integration(unittest.TestCase):
    def setUp(self):
        self.t=now().replace(second=0,microsecond=0)
        self.s=Store(':memory:',lambda:self.t)
        self.addCleanup(self.s.db.close)
        self.s.host=Host(os.environ['D01_HOST'])
        self.s.weights=True
        h=server.make(('127.0.0.1',0),'REPLAY',self.s)
        self.h=h
        threading.Thread(target=h.serve_forever,daemon=True).start()
        self.addCleanup(h.server_close)
        self.addCleanup(h.shutdown)

    def api(self,path,body=None):
        c=HTTPConnection(*self.h.server_address,timeout=7)
        c.request('POST' if body else 'GET','/api/'+path,json.dumps(body),{'X-Pet':'1'})
        resp=c.getresponse()
        result=json.loads(resp.read())
        c.close()
        return resp.status,result

    def test_history_and_cloud(self):
        status,r=self.api('status')
        self.assertEqual((status,r['hopper_weight_g'],r['bowl_weight_g']),(200,170.23,19.15))
        self.assertEqual(len(self.api('history')[1]['telemetry']),10)
        self.h.mode='LIVE'
        with patch.object(data,'query',side_effect=cloud.CloudError('OFFLINE')):
            status,r=self.api('status')
            self.assertEqual((status,r['source'],r['connection']),(502,'LIVE','OFFLINE'))

    def test_paths(self):
        for i,(scenario,status,reason) in enumerate([
            ('ok','ACCEPTED_SIMULATED','Target'),('expired','EXPIRED','Expired'),
            ('latch','REJECTED','Dispense'),('invalid','REJECTED','Weight'),
            ('missing','REJECTED','Servo'),('unstable','FAILED','SettleTimeout'),
            ('noack','FAILED','ServoFault')]):
            self.s.host.scenario=scenario
            req=dict(request_id='m'+str(i),mode='SIMULATED',target_g=20,
                     expires_at=(self.t+timedelta(seconds=60)).isoformat())
            code,e=self.api('feed',req)
            self.assertEqual(code,200)
            self.assertEqual(e['status'],status,e)
            d=e['d01']
            self.assertEqual(d.get('result',d)['reason'],reason)
            self.assertEqual(d['request']['source'],'REMOTE_MANUAL')
            self.assertEqual(self.api('feed',req)[1],e)
            self.assertEqual(self.api('requests/'+req['request_id'])[1],e)
            if scenario=='ok':
                self.assertEqual(d['repeat'],'Duplicate')
                self.assertEqual(d['result']['status'],'COMPLETED')
            print('HOST',scenario,status,reason)
        self.s.host.scenario='ok'
        self.api('schedules',dict(time=(self.t+timedelta(minutes=1)).strftime('%H:%M'),enabled=True,target_g=12))
        self.t+=timedelta(minutes=1)
        self.s.tick()
        self.s.tick()
        events=self.api('events')[1]
        self.assertEqual(len(events),8)
        d=events[0]['d01']
        self.assertEqual(d['request']['source'],'SCHEDULE')
        self.assertEqual(d['request']['occurrence_id'],d['request']['request_id'])
        self.assertEqual(d['result']['status'],'COMPLETED')
        print('HOST schedule COMPLETED, repeated tick and manual ID dedup PASS')
