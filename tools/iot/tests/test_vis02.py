import os
import unittest
from unittest.mock import patch
from backend.vision import read_events
from backend import data
from backend.store import Store

@unittest.skipUnless(os.getenv('VIS02_EVENTS'),'requires original VIS02 offline file')
class Vision(unittest.TestCase):
    def test_read_only(self):
        s=Store(':memory:')
        self.addCleanup(s.db.close)
        rows=read_events(os.environ['VIS02_EVENTS'])
        self.assertEqual(len(rows),10)
        cases={r['session_id']:r for r in rows}
        self.assertEqual(cases['falling']['rule_b_state'],'EATING')
        self.assertEqual(cases['falling']['eating'],'NOT_EATING')
        self.assertEqual(cases['vision_error']['eating'],'UNKNOWN')
        self.assertEqual(cases['empty']['eating'],'EATING')
        for row in rows:
            s.vision=[row]
            with patch.object(data,'query',side_effect=AssertionError):
                r=data.status('REPLAY',s)
            self.assertEqual(r['data_source'],'SYNTHETIC_SCENARIO')
            self.assertIsNone(r['hopper_weight_g'])
            self.assertNotIn('accepted',r)
        self.assertFalse(s.events())
