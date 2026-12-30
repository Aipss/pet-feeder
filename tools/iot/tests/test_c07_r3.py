import io
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from backend import c07, staging
from backend.store import CN


class ModelDiagnostics(unittest.TestCase):
    def check(self, step):
        template = Path(c07.__file__).with_name('schedule_notice.json')
        svc = json.loads(template.read_text(encoding='utf8'))
        for f in svc['output']:
            if f['identifier'] in ('ack_rev','ack_next'):
                specs = f['dataType']['specs']
                self.assertEqual(specs.pop('step'), '1')
                if step is not ...:
                    specs['step'] = step
        payload = dict(code=0, data=dict(properties=[{}]*19,
                       services=[dict(identifier='not_for_output'),svc], authorization='never_print'))
        with patch.object(c07.cloud,'config',return_value=('product_id=P&device_name=D','dummy')), \
                patch.object(c07,'HTTPSConnection') as conn, redirect_stdout(io.StringIO()) as out:
            r = conn.return_value.getresponse.return_value
            r.status = 200
            r.read.return_value = json.dumps(payload).encode()
            if type(step) in (str,int) and str(step)=='1':
                c07.inspect_model()
                self.assertIn('MODEL_CONTRACT_MATCH=PASS',out.getvalue())
            else:
                with self.assertRaisesRegex(SystemExit,'output.ack_rev.step, output.ack_next.step'):
                    c07.inspect_model()
            self.assertEqual(conn.return_value.request.call_args.args[0],'GET')
        self.assertNotIn('never_print',out.getvalue())
        self.assertNotIn('not_for_output',out.getvalue())
        return [json.loads(x.split(' ',1)[1]) for x in out.getvalue().splitlines() if x.startswith('MODEL_DIFF ')]

    def test_steps(self):
        for v in (0,'2',None,True,1.0,...,'never_print'):
            with self.subTest(actual=v):
                diffs = self.check(v)
                self.assertEqual(len(diffs),2)
                for d in diffs:
                    self.assertEqual(d['expected'],'1')
                    self.assertEqual(d['missing'],v is ...)
                    self.assertEqual(d['actual_type'],'MISSING' if v is ... else type(v).__name__)
        for v in ('1',1):
            self.assertEqual(self.check(v),[])


class Staging(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'staging.sqlite'
        self.clock = datetime(2026,12,31,7,59,59,tzinfo=CN)
        self.plan = dict(time='08:00',target_g=12,enabled=True)

    def test_isolation(self):
        local = staging.StagingPlans(self.path)
        local.change(self.plan)
        local.db.close()
        with self.assertRaisesRegex(ValueError,'Staging'):
            c07.RemotePlans(self.path,'offline')
        other = self.path.with_name('formal.sqlite')
        c07.RemotePlans(other,'offline',call=lambda _:self.fail()).db.close()
        with self.assertRaises(ValueError):
            staging.StagingPlans(other)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT binding FROM snapshot').fetchone()[0],'STAGING_ONLY')

    def test_due_no_dispatch(self):
        db = staging.StagingPlans(self.path,clock=lambda:self.clock)
        self.addCleanup(db.db.close)
        db.change(self.plan)
        self.clock += timedelta(seconds=2)
        db.tick()
        with self.assertRaises(ValueError):
            db.feed({})
        self.assertEqual(db.events(),[])
        self.assertEqual(db.snapshot()['label'],'NOT_SYNCED')

    def test_worker_bypass(self):
        with patch.object(sys,'argv',['c07','--staging','--db',str(self.path)]), \
             patch.object(c07.cloud,'config') as config,patch.object(c07,'RemotePlans') as live, \
             patch.object(c07.server,'ThreadingHTTPServer') as http,patch.object(threading,'Thread') as thread:
            c07.main()
            http.assert_called_once_with(('127.0.0.1',8768),c07.Handler)
            thread.assert_not_called()
            live.assert_not_called()
            config.assert_not_called()
            http.return_value.__enter__.return_value.store.db.close()

    def test_http(self):
        with patch.object(c07,'HTTPSConnection') as cloud,patch.object(c07.cloud,'HTTPSConnection') as read:
            with c07.server.ThreadingHTTPServer(('127.0.0.1',0),c07.Handler) as http:
                http.store=staging.StagingPlans(self.path)
                http.mode=staging.MODE
                threading.Thread(target=http.serve_forever,daemon=True).start()
                def req(method,path,mode='STAGING'):
                    client=HTTPConnection(*http.server_address,timeout=3)
                    client.request(method,path,json.dumps(self.plan),{'Host':'127.0.0.1:8768','X-Pet':'1','X-C07':mode})
                    res=client.getresponse()
                    obj=json.loads(res.read())
                    client.close()
                    return res.status,obj
                try:
                    for path in ['/health','/api/status','/api/c07/plans']:
                        self.assertIs(req('GET',path)[1]['cloud_dispatch'],False)
                    self.assertEqual(req('POST','/api/feed')[0],403)
                    self.assertEqual(req('POST','/api/c07/schedules','LIVE_LOCKED')[0],403)
                    self.assertEqual(req('POST','/api/c07/schedules')[0],200)
                    self.plan.update(enabled=False,target_g=17)
                    self.assertEqual(req('PUT','/api/c07/schedules/1')[0],200)
                    self.assertEqual(req('GET','/api/events')[1],[])
                    req('GET','/api/history')
                finally:
                    http.shutdown()
                    http.store.db.close()
            again=staging.StagingPlans(self.path)
            self.addCleanup(again.db.close)
            self.assertFalse(again.plans()[0]['enabled'])
            self.assertEqual(again.plans()[0]['target_g'],17)
            cloud.assert_not_called()
            read.assert_not_called()
