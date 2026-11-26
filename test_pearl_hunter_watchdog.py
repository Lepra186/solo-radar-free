import tempfile
import unittest
from pathlib import Path
from pearl_hunter_watchdog import Guard, VirtualWatchdog
from pearl_hunter_virtual_executor import VirtualRig
from pearl_hunter_virtual_cycle import VirtualCycle
from pearl_hunter_engine import Observation

class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.directory=self.tmp.name; self.guard=Guard(self.directory)
        self.rig=VirtualRig(sheet=2); self.w=VirtualWatchdog(self.directory,self.rig)
    def test_heartbeat_timeout_and_return(self):
        self.guard.arm(100,190)
        self.assertEqual(self.w.step(129)['status'],'monitoring')
        self.assertEqual(self.w.step(130)['status'],'pool_requested')
        self.assertEqual(self.w.step(145)['status'],'pool_confirmed')
        self.assertEqual(Guard(self.directory).read()['state'],'blocked')
    def test_expiry_cancels_pending_solo(self):
        self.rig.sheet=1; self.rig.request(2,180); self.guard.arm(100,190)
        self.guard.heartbeat(175)
        self.assertEqual(self.w.step(190)['status'],'pool_requested')
        self.assertEqual(self.w.step(205)['status'],'pool_confirmed')
    def test_offline_and_recovery(self):
        self.guard.arm(100,190); self.rig.online=False
        self.assertEqual(self.w.step(140)['status'],'unreachable')
        self.rig.online=True
        self.assertEqual(VirtualWatchdog(self.directory,self.rig).step(141)['status'],'pool_requested')
    def test_corrupt_guard_fails_closed(self):
        self.guard.path.write_text('{}')
        self.assertEqual(self.w.step(100)['status'],'pool_requested')
        self.assertEqual(self.guard.read()['state'],'blocked')
    def test_restart_does_not_reenter(self):
        self.guard.arm(100,190); self.rig.sheet=1
        c=VirtualCycle(self.directory,self.rig)
        history=[(i,1e-12) for i in range(60)]
        for t in range(600,2400,60):
            r=c.tick(t,[Observation(s,t,1e20,1440) for s in ('a','b')],history,86400000,t)
            c.credit_pool(t-60,t,86400000,True)
            self.assertTrue(r['safety_blocked'])
        self.assertEqual(self.rig.commands,[])
    def test_unknown_sheet_untouched(self):
        self.guard.block(); self.rig.sheet=99
        self.assertEqual(self.w.step(100)['status'],'unknown_sheet')
        self.assertEqual(self.rig.commands,[])
    def test_no_heartbeat_when_idle(self):
        self.rig.sheet=1
        self.assertEqual(self.w.step(100)['status'],'monitoring')
        self.assertEqual(self.rig.commands,[])
