import sqlite3
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_shadow_trial import trial
from pearl_hunter_prl_ledger import cycle

ACCOUNT='a'*64
NOW=1000000

class TrialTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'earnings.sqlite3'
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE earnings (account TEXT PRIMARY KEY, ts INTEGER, total INTEGER, baseline INTEGER)')
            db.execute('CREATE TABLE earnings_events (account TEXT, start_ts INTEGER, end_ts INTEGER, delta INTEGER, PRIMARY KEY(account,end_ts))')
            db.execute('INSERT INTO earnings VALUES (?,?,?,?)',(ACCOUNT,NOW*1000,18000,0))
            db.execute('INSERT INTO earnings_events VALUES (?,?,?,?)',(ACCOUNT,(NOW-60)*1000,NOW*1000,18000))
        self.d=dict(live=False,signal='POOL',switching_allowed=False,local_pool_ok=True,timestamp=NOW,history_regime='legacy',indicative_window_seconds=1800,
                    strategy=dict(status='indicative_comparison',indicative_opportunity=True,live=False,candidate=False,operationally_fresh=True,history_only=False),
                    network_crosscheck=dict(live=False,status='numerically_close',peryn_height=100))
        self.e=dict(live=False,operationally_fresh=True,wallet_timestamp=NOW,journal_timestamp=NOW,quote_timestamp=NOW,daily_atoms=86400)
        self.n=dict(live=False,sources=[dict(source='Peryn',eligible=True,unit='MAC/s',height=100,provider_timestamp=NOW)])

    def run_trial(self):
        return trial(self.path,ACCOUNT,self.d,self.e,self.n,NOW)

    def test_real_sqlite_shadow_reservation_and_duplicate(self):
        r=self.run_trial()
        self.assertTrue(r['virtual_reservation_made'])
        self.assertEqual(r['cost_atoms'],1800)
        self.assertEqual(r['remaining_shadow_atoms'],0)
        self.assertFalse(r['live'])
        self.assertFalse(r['switching_allowed'])
        self.assertEqual(self.run_trial()['reason'],'reservation_active')

    def test_shadow_income_during_solo_not_recredited(self):
        self.run_trial()
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT INTO earnings_events VALUES (?,?,?,?)',(ACCOUNT,(NOW+60)*1000,(NOW+120)*1000,100000))
            db.execute('INSERT INTO earnings_events VALUES (?,?,?,?)',(ACCOUNT,(NOW+1800)*1000,(NOW+1860)*1000,10000))
        r=cycle(self.path,ACCOUNT,NOW+1860)
        self.assertEqual(r['credit_atoms'],2800)
        self.assertEqual(r['remaining_shadow_atoms'],1000)

    def test_warmup_no_reservation(self):
        self.d['strategy']['status']='history_warmup'
        self.assertFalse(self.run_trial()['virtual_reservation_made'])
        self.assertEqual(cycle(self.path,ACCOUNT,NOW)['spent_shadow_atoms'],0)

    def test_stale_no_reservation(self):
        self.e['quote_timestamp']=NOW-121
        self.assertEqual(self.run_trial()['reason'],'shadow_inputs_stale')

    def test_disagreement_no_reservation(self):
        self.d['network_crosscheck']['status']='disagreement'
        self.assertEqual(self.run_trial()['reason'],'shadow_crosscheck_missing')

    def test_pool_or_budget_not_ready(self):
        self.d['local_pool_ok']=False
        self.assertEqual(self.run_trial()['reason'],'shadow_inputs_unconfirmed')
        self.d['local_pool_ok']=True
        self.d['indicative_window_seconds']=0
        self.assertEqual(self.run_trial()['reason'],'insufficient_shadow_reserve')
