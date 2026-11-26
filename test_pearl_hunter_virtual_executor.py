import unittest
from pearl_hunter_plan import Lease
from pearl_hunter_virtual_executor import VirtualRig, VirtualExecutor

class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.rig=VirtualRig()
        self.exe=VirtualExecutor(self.rig)
        self.lease=Lease(0,120,60000,True)
    def step(self,t,block=False):
        r=self.exe.tick(t,self.lease,True,60000,block)
        self.assertFalse(r['live'])
        return r['status']
    def test_confirm_and_expire(self):
        self.assertEqual(self.step(0),'pool_confirmed')
        self.assertEqual(self.step(1),'command_pending')
        self.assertEqual(self.step(10),'awaiting_confirmation')
        self.assertEqual(self.step(16),'solo_confirmed')
        self.assertEqual(self.step(120),'command_pending')
        self.assertEqual(self.step(135),'pool_confirmed')
        self.assertEqual(self.rig.commands,[(1,2),(120,1)])
    def test_stuck_transition_falls_back(self):
        self.step(0)
        self.rig.stuck=True
        self.step(1)
        self.assertEqual(self.step(31),'command_pending')
        self.assertEqual(self.rig.commands[-1],(31,1))
        self.rig.stuck=False
        self.assertEqual(self.step(46),'pool_confirmed')
    def test_network_loss_and_restart(self):
        self.step(0); self.step(1); self.step(16)
        self.rig.online=False
        self.assertEqual(self.step(17),'unreachable')
        self.rig.online=True
        self.exe=VirtualExecutor(self.rig)
        self.assertEqual(self.step(18),'command_pending')
        self.assertEqual(self.step(33),'pool_confirmed')
    def test_block_cancels_pending_solo(self):
        self.step(0); self.step(1)
        self.assertEqual(self.step(2,True),'command_pending')
        self.assertEqual(self.rig.commands[-1],(2,1))
        self.assertEqual(self.step(17,True),'pool_confirmed')
    def test_unknown_sheet_no_command(self):
        self.rig.sheet=99
        self.assertEqual(self.step(0),'unknown_sheet')
        self.assertEqual(self.rig.commands,[])
    def test_rejected_command(self):
        self.step(0); self.rig.reject=True
        self.assertEqual(self.step(1),'command_rejected')
        self.assertEqual(self.step(2),'pool_confirmed')
    def test_failed_lease_cannot_restart_solo(self):
        self.step(0); self.rig.stuck=True; self.step(1)
        self.step(31); self.rig.stuck=False; self.step(46)
        self.assertEqual(self.step(47),'pool_confirmed')
        self.assertEqual(self.rig.commands,[(1,2),(31,1)])
        self.lease=Lease(120,240,60000,True)
        self.assertEqual(self.step(120),'command_pending')
