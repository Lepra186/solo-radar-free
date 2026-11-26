import unittest
import json
import tempfile
import os
from pathlib import Path
from pearl_hunter_telemetry import parse, read

class TelemetryTests(unittest.TestCase):
    def payload(self):
        return {'params': {'miner':'custom','passwd':'secret','total_khs':389833553720,
            'miner_stats':{'hs':[194929534346,194904020374],'hs_units':'khs','algo':'pearlhash'}}}
    def test_rates_and_no_secrets(self):
        r=parse(self.payload(),1000,1001)
        self.assertEqual(r['total_ths'],389.833555)
        self.assertFalse(r['budget_eligible'])
        self.assertFalse(r['network_units_verified'])
        self.assertNotIn('secret',json.dumps(r))
    def test_stale_future(self):
        for now in (999,1121):
            with self.assertRaises(ValueError): parse(self.payload(),1000,now)
    def test_wrong_units(self):
        d=self.payload(); d['params']['miner_stats']['hs_units']='hs'
        with self.assertRaises(ValueError): parse(d,1000,1001)
    def test_missing_gpu(self):
        d=self.payload(); d['params']['miner_stats']['hs'][0]=0
        with self.assertRaises(ValueError): parse(d,1000,1001)
    def test_wrong_total(self):
        d=self.payload(); d['params']['total_khs']=1
        with self.assertRaises(ValueError): parse(d,1000,1001)
    def test_file_and_encoded_stats(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'stat.json'; d=self.payload()
            d['params']['miner_stats']=json.dumps([d['params']['miner_stats']])
            p.write_text(json.dumps(d)); os.utime(p,(1000,1000))
            self.assertEqual(read(p,lambda:1001)['signal'],'POOL')
