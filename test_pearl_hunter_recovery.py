import unittest
from pearl_hunter_recovery import recover

class RecoveryTests(unittest.TestCase):
    def run_case(self,**kw):
        self.calls=[]
        def record(name,result):
            def f(): self.calls.append(name); return result
            return f
        args=dict(revoke=record('revoke',None),state=lambda:'clear',restore=record('restore',True),
                  idle=lambda:True,start=record('start',None),healthy=lambda:False,sleep=lambda _:None)
        args.update(kw)
        return recover(**args)
    def test_healthy_no_restart(self):
        self.assertEqual(self.run_case(healthy=lambda:True),'pool_verified')
        self.assertEqual(self.calls,['revoke','restore'])
    def test_empty_starts_once(self):
        self.assertEqual(self.run_case(),'pool_unconfirmed')
        self.assertEqual(self.calls,['revoke','restore','start'])
    def test_unknown_slot_never_starts(self):
        self.assertEqual(self.run_case(state=lambda:'unknown'),'restore_unconfirmed')
        self.assertEqual(self.calls,['revoke'])
    def test_restore_failure_never_starts(self):
        self.assertEqual(self.run_case(restore=lambda:False),'restore_unconfirmed')
        self.assertEqual(self.calls,['revoke'])
    def test_existing_screen_never_starts(self):
        self.assertEqual(self.run_case(idle=lambda:False),'pool_unconfirmed')
        self.assertEqual(self.calls,['revoke','restore'])
    def test_start_then_verified(self):
        def healthy(): return 'start' in self.calls
        self.assertEqual(self.run_case(healthy=healthy),'pool_verified')
        self.assertEqual(self.calls,['revoke','restore','start'])
    def test_race_before_start(self):
        values=iter([True,True,False]+[False]*100)
        self.assertEqual(self.run_case(idle=lambda:next(values)),'pool_unconfirmed')
        self.assertEqual(self.calls,['revoke','restore'])
