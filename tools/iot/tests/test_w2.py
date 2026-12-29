import unittest
from unittest.mock import patch
from backend import data
from types import SimpleNamespace

class Pairing(unittest.TestCase):
    def setUp(self):
        self.now=data.now()
        self.t=int(self.now.timestamp()*1000)

    def read(self,*rows):
        data_rows=[dict(identifier=k,time=self.t+dt,value=v) for k,dt,v in rows]
        with patch.object(data,'query',return_value=data_rows),patch.object(data,'now',return_value=self.now):
            return data.status('LIVE',SimpleNamespace(session='unit',fault=False))

    def test_exact_zero_and_old_noncore(self):
        s=self.read(('hopper_weight_valid',0,True),('hopper_weight_g',0,0),
                    ('bowl_weight_valid',-16,True),('bowl_weight_g',-16,19.13),
                    ('vision_valid',-60000,False))
        self.assertEqual((s['hopper_weight_g'],s['bowl_weight_g'],s['stale']),(0,19.13,False))
        self.assertTrue(s['field_stale']['vision_valid'])

    def test_mismatch_or_false(self):
        for dt,gate in [(-1,True),(-16,True),(0,False),(-40000,False)]:
            s=self.read(('hopper_weight_valid',0,gate),('hopper_weight_g',dt,170.04))
            self.assertIsNone(s['hopper_weight_g'])

    def test_conflicting_duplicate(self):
        s=self.read(('bowl_weight_valid',0,True),('bowl_weight_valid',0,False),('bowl_weight_g',0,1))
        self.assertIsNone(s['bowl_weight_g'])

    def test_stale_not_current(self):
        s=self.read(('hopper_weight_valid',-31000,True),('hopper_weight_g',-31000,30))
        self.assertFalse(s['valid']['hopper_weight_g'])
        self.assertTrue(s['stale'])
