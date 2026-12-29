import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from backend import data
from backend.d01 import Host
from backend.store import Store, CN, datetime, timedelta

class Limits(unittest.TestCase):
    def setUp(self):
        self.t = datetime(2026,12,30,7,59,tzinfo=CN)
        self.s = Store(':memory:',lambda:self.t)
        self.addCleanup(self.s.db.close)
        self.plan = dict(time='08:00',target_g=12,enabled=True)

    def test_boundaries(self):
        plan_id=self.s.change(self.plan)['id']
        for i,g in enumerate([4,5,12,20,21,23,27,51,5.5,12.0,-2,True,False,None,'12','abc']):
            with self.subTest(target=g):
                request=dict(mode='SIMULATED',request_id=str(i),target_g=g,
                             expires_at=(self.t+timedelta(seconds=60)).isoformat())
                plan=dict(self.plan,target_g=g)
                result=self.s.feed(request)
                if type(g) is int and g in (5,12,20):
                    self.assertEqual(result['status'],'ACCEPTED_SIMULATED')
                    self.s.change(plan)
                    self.s.change(plan,plan_id)
                else:
                    self.assertEqual(result['status'],'REJECTED')
                    with self.assertRaises(ValueError):
                        self.s.change(plan)
                    with self.assertRaises(ValueError):
                        self.s.change(plan,plan_id)
                    with self.assertRaises(ValueError):
                        Host.run(None,request,1)
        self.t+=timedelta(minutes=1)
        self.s.tick()
        self.assertEqual(sorted(e['target_g'] for e in self.s.events()
                                if e['source']=='SCHEDULE'),[5,12,20,20])

    def test_capabilities(self):
        for mode in ('MOCK','REPLAY'):
            self.assertEqual(data.status(mode,self.s)['capabilities'],
                             dict(min_target_g=5,max_target_g=20,default_target_g=20,step_g=1))

    def test_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'legacy.db'
            old=Store(path)
            # Explicit pre-C03 fixture. Preserve the original flags and audit.
            with old.db:
                old.db.execute('INSERT INTO plans VALUES(1,?,?,?,?)',
                               ('08:00',23,1,self.t.isoformat()))
                old.db.execute('INSERT INTO audit VALUES(?,?,?)',
                               ('legacy',None,'{"target_g":27,"status":"ACCEPTED_SIMULATED"}'))
            old.db.close()
            self.t+=timedelta(minutes=1)
            s=Store(path,lambda:self.t)
            try:
                s.host=Mock()
                s.tick()
                s.host.run.assert_not_called()
                p=s.plans()[0]
                self.assertTrue(p['stored_enabled'])
                self.assertFalse(p['enabled'])
                self.assertIn('5–20',p['blocked_reason'])
                self.assertIsNone(p['next'])
                self.assertEqual(tuple(s.db.execute('SELECT target_g,enabled FROM plans').fetchone()),(23,1))
                self.assertEqual(s.get('legacy')['target_g'],27)
                self.assertEqual(s.db.execute('SELECT count(*) FROM audit').fetchone()[0],1)
                s.change(self.plan,1)
                self.assertTrue(s.plans()[0]['enabled'])
            finally:
                s.db.close()
