import json
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_status import latest_report, render, history

class StatusTests(unittest.TestCase):
    def setUp(self):
        self.d=dict(live=False,switching_allowed=False,signal='POOL',local_pool_ok=True,remaining_shadow_atoms=1234567,estimated_daily_atoms=350000000,indicative_window_seconds=0,blockers=['network_unverified'])
        self.r=dict(mode='SHADOW',live=False,switching_allowed=False,signal='POOL',status='observed',timestamp=1000,supervisor=self.d)
    def test_fresh(self):
        s=render(self.r,1010,(4,100,1000))
        self.assertIn('0.01234567 PRL',s)
        self.assertIn('4 замеров',s)
        self.assertIn('Peryn: подтверждён',s)
    def test_stale_or_future(self):
        for now in (999,1241):
            self.assertIn('неизвестен',render(self.r,now))
    def test_unsafe_nested_report(self):
        self.d['live']=True
        self.assertIn('некорректно',render(self.r,1000))
    def test_latest_failure_not_hidden(self):
        error=dict(mode='SHADOW',live=False,error='ValueError')
        self.assertEqual(latest_report(json.dumps(self.r)+'\n'+json.dumps(error)+'\nFinished'),error)
    def test_missing_db_does_not_create(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'peryn.wallet').write_text('test')
            self.assertEqual(history(p),(None,None,None))
            self.assertEqual(len(list(p.iterdir())),1)
    def test_unknown_blocker_no_secret(self):
        self.d['blockers']=['secret-string']
        self.assertNotIn('secret-string',render(self.r,1000))
