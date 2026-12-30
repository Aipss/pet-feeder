"""No external network. Exercise both thread orderings and schema drift."""
import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import patch
from backend.c07 import RemotePlans, inspect_model
from backend.store import CN
from tests.test_c07 import ok


class R1(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'c07.sqlite'
        self.t = datetime(2026,12,31,7,59,59,tzinfo=CN)
        self.plan = dict(time='08:00',target_g=12,enabled=True)
        self.s = RemotePlans(self.path,'offline',lambda:self.t,ok)
        self.addCleanup(self.s.db.close)

    def trigger(self):
        self.s.change(self.plan)
        self.t += timedelta(seconds=1)
        self.s.tick()

    def test_empty_reboot_clear(self):
        calls=[]
        self.s.call=lambda p:calls.append(p) or ok(p)
        self.assertEqual(self.s.sync(),'SYNCED')
        self.assertEqual((calls[0]['next_utc'],calls[0]['rev']),(0,1))
        self.s.change(self.plan)
        self.s.change(None,1,True)
        snap=self.s.snapshot()
        self.assertEqual(snap['next_utc'],0)
        self.s.db.close()
        s=RemotePlans(self.path,'offline',lambda:self.t,ok)
        self.addCleanup(s.db.close)
        self.assertEqual(s.snapshot()['rev'],snap['rev'])
        self.assertTrue(s.changed.is_set())
        self.assertEqual(s.sync(),'SYNCED')

    def race(self,first_due):
        entered,release,attempt=threading.Event(),threading.Event(),threading.Event()
        calls=[]
        def send(p):
            calls.append(p)
            if len(calls)==1:
                entered.set()
                if not release.wait(3):
                    raise TimeoutError()
            return ok(p)
        self.s.call=send
        self.trigger()
        first,second=self.s.send_one,self.s.sync
        if not first_due:
            first,second=second,first
        a=threading.Thread(target=first,daemon=True)
        a.start()
        self.assertTrue(entered.wait(2))
        self.s.change(dict(self.plan,time='11:00'))
        def follow():
            attempt.set()
            second()
        b=threading.Thread(target=follow,daemon=True)
        b.start()
        try:
            self.assertTrue(attempt.wait(1))
            b.join(.1)
            self.assertEqual(len(calls),1)
        finally:
            release.set()
            a.join(2)
            b.join(2)
        self.assertFalse(a.is_alive() or b.is_alive())
        self.assertEqual(len(calls),2)
        self.assertLess(calls[0]['rev'],calls[1]['rev'])
        self.assertEqual(self.s.events()[0]['status'],'DEVICE_LOCKED')

    def test_due_first(self):
        self.race(True)

    def test_sync_first(self):
        self.race(False)

    def test_timeout_no_replay(self):
        self.trigger()
        self.s.call=lambda p:(_ for _ in ()).throw(TimeoutError())
        self.s.send_one()
        self.s.call=ok
        self.s.tick()
        self.assertFalse(self.s.send_one())
        self.assertEqual(self.s.events()[0]['status'],'NO_REPLY')
        self.assertEqual(self.s.sync(),'SYNCED')

    def test_schema_drift(self):
        m=json.loads((Path(__file__).resolve().parents[1]/'backend/schedule_notice.json').read_text())
        with patch('backend.c07.cloud.config',return_value=('product_id=P&device_name=D','dummy')),patch('backend.c07.HTTPSConnection') as conn,redirect_stdout(io.StringIO()):
            r=conn.return_value.getresponse.return_value
            r.status=200
            for side in ('input','output'):
                for field in m[side]:
                    for name in field['dataType']['specs']:
                        with patch.dict(field['dataType']['specs'],{name:'different'}):
                            r.read.return_value=json.dumps(dict(code=0,data=dict(services=[m]))).encode()
                            with self.assertRaisesRegex(SystemExit,'MODEL_CONTRACT_MATCH=FAIL'):
                                inspect_model()
            m['fuctionType']=m.pop('functionType')
            for value in ('s','a','async'):
                m['callType']=value
                r.read.return_value=json.dumps(dict(code=0,data=dict(services=[m]))).encode()
                if value=='s':
                    inspect_model()
                else:
                    with self.assertRaisesRegex(SystemExit,'callType'):
                        inspect_model()
            for services in ([],[m,m]):
                r.read.return_value=json.dumps(dict(code=0,data=dict(services=services))).encode()
                with self.assertRaisesRegex(SystemExit,'SCHEDULE_NOTICE_DEFINED='):
                    inspect_model()
