import unittest
from pearl_hunter_local_gate import decide

class GateTests(unittest.TestCase):
    def setUp(self):
        self.lease=dict(boot_id='boot-a',issued=100,deadline=1900,heartbeat=199,
                        reserved_atoms=100,cost_atoms=100,shadow_only=True)

    def check(self,mode='POOL',now=200,boot='boot-a',**changes):
        return decide(mode,dict(self.lease,**changes),boot,now,profile_ok=True,controller_ok=True)

    def test_valid_is_only_shadow(self):
        r=self.check()
        self.assertEqual(r['proposed_profile'],'SOLO')
        self.assertFalse(r['live'])
        self.assertFalse(r['switching_allowed'])

    def test_reboot_and_dead_controller(self):
        self.assertTrue(self.check(mode='SOLO',boot='boot-b')['return_required'])
        r=decide('SOLO',self.lease,'boot-a',200,profile_ok=True,controller_ok=False)
        self.assertTrue(r['return_required'])

    def test_heartbeat_and_return_margin(self):
        self.assertEqual(self.check(mode='SOLO',now=229)['reason'],'heartbeat_expired')
        self.assertEqual(self.check(mode='SOLO',now=1810,heartbeat=1809)['reason'],'return_margin_reached')
        self.assertEqual(self.check(mode='SOLO',now=1900,heartbeat=1899)['proposed_profile'],'POOL')

    def test_bad_lease(self):
        for changes in (dict(cost_atoms=101),dict(deadline=7401),dict(heartbeat=201),dict(shadow_only=False),dict(reserved_atoms=True)):
            self.assertEqual(self.check(**changes)['proposed_profile'],'POOL')

    def test_unknown_never_overwritten(self):
        for mode,ok in (('UNKNOWN',True),('POOL',False),('SOLO',False)):
            r=decide(mode,self.lease,'boot-a',200,profile_ok=ok,controller_ok=True)
            self.assertEqual(r['proposed_profile'],'HOLD')

    def test_missing_lease(self):
        r=decide('POOL',None,'boot-a',200,profile_ok=True,controller_ok=True)
        self.assertEqual(r['proposed_profile'],'POOL')
