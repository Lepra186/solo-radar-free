import tempfile
import unittest
from pathlib import Path
import json
from pearl_hunter_engine import Observation
from pearl_hunter_virtual_executor import VirtualRig
from pearl_hunter_virtual_cycle import VirtualCycle

class CycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rig = VirtualRig()
        self.cycle = VirtualCycle(self.tmp.name, self.rig)
        self.history = [(i, 1e-12) for i in range(60)]
    def tick(self, now, fresh=True, block=False):
        samples = [Observation(s, now if fresh else now-121, 1e20, 1440) for s in ('a','b')]
        return self.cycle.tick(now, samples, self.history, 86400000, now, block)
    def funded(self):
        self.tick(0)
        for t in range(0, 1140, 60):
            self.tick(t+60,False)
            self.cycle.credit_pool(t,t+60,86400000,True)
    def test_no_budget_no_solo(self):
        self.tick(0)
        self.tick(1200)
        self.assertEqual(self.rig.commands, [])
    def test_reserve_before_switch_and_return(self):
        self.funded()
        self.assertEqual(self.tick(1200)['status'],'command_pending')
        data = json.loads(Path(self.tmp.name,'ledger.json').read_text())
        self.assertEqual(data['spent'],120000)
        self.assertEqual(data['last_end'],1320)
        self.assertEqual(self.tick(1215)['status'],'solo_confirmed')
        self.assertEqual(self.tick(1290)['status'],'command_pending')
        self.assertEqual(self.tick(1305)['status'],'pool_confirmed')
        self.assertFalse(self.tick(1320,False)['budget_overrun'])
        self.assertEqual(self.rig.commands,[(1200,2),(1290,1)])
    def test_stale_data_aborts_and_no_refund(self):
        self.funded(); self.tick(1200); self.tick(1215)
        self.assertEqual(self.tick(1216,False)['status'],'command_pending')
        self.assertEqual(self.tick(1231,False)['status'],'pool_confirmed')
        self.tick(1232)
        self.assertEqual(self.rig.commands,[(1200,2),(1216,1)])
        self.assertEqual(json.loads(Path(self.tmp.name,'ledger.json').read_text())['spent'],120000)
    def test_restart_returns_pool_without_new_reservation(self):
        self.funded(); self.tick(1200); self.tick(1215)
        self.cycle = VirtualCycle(self.tmp.name,self.rig)
        self.assertEqual(self.tick(1216)['status'],'command_pending')
        self.assertEqual(self.tick(1231)['status'],'pool_confirmed')
        self.tick(1232)
        self.assertEqual(self.rig.commands,[(1200,2),(1216,1)])
    def test_corrupt_ledger_no_switch(self):
        self.funded()
        Path(self.tmp.name,'ledger.json').write_text('{}')
        self.tick(1200)
        self.assertEqual(self.rig.commands,[])
    def test_failed_return_reports_overrun(self):
        self.funded(); self.tick(1200); self.tick(1215)
        self.rig.online=False
        self.assertTrue(self.tick(1320)['budget_overrun'])
        self.rig.online=True
        self.assertEqual(self.tick(1321)['status'],'command_pending')
        r = self.tick(1336)
        self.assertEqual(r['status'],'pool_confirmed')
        self.assertTrue(r['budget_overrun'])
    def test_future_credit_rejected(self):
        self.tick(0)
        self.cycle.credit_pool(0,60,86400000,True)
        self.assertEqual(json.loads(Path(self.tmp.name,'ledger.json').read_text())['credits'],[])
    def test_quote_increase_forces_fallback(self):
        self.funded(); self.tick(1200); self.tick(1215)
        samples = [Observation(s,1216,1e20,1440) for s in ('a','b')]
        r = self.cycle.tick(1216,samples,self.history,172800000,1216)
        self.assertEqual(r['status'],'command_pending')
        self.assertEqual(self.rig.commands[-1],(1216,1))
