import unittest
from types import SimpleNamespace
from pearl_hunter_window_executor import run_window


class WindowTests(unittest.TestCase):
    def run_case(self, **kw):
        self.t=0
        self.calls=[]
        self.active=False
        def run(argv,timeout):
            self.calls.append(argv); self.active=True
            return SimpleNamespace(returncode=0)
        def state(run): return 'busy' if self.active else 'absent'
        def clear(run):
            self.calls.append('cleanup'); self.active=False; return True
        def sleep(n): self.t+=n
        params=dict(permit=lambda:True,owns_slot=lambda:True,pool_stopped=lambda:True,
                    stopped=lambda:False,build=lambda *a:['systemd-run','--no-block','--','dummy'],
                    run=run,state=state,clear=clear,clock=lambda:self.t,sleep=sleep)
        params.update(kw)
        return run_window(2,1,'boot',['dummy'],2,**params)
    def test_deadline_cleans_before_pool(self):
        self.assertEqual(self.run_case(),dict(target='POOL',reason='deadline'))
        self.assertEqual(self.calls,[['systemd-run','--','dummy'],'cleanup'])
        self.assertFalse(self.active)
    def test_no_permit(self):
        self.assertEqual(self.run_case(permit=lambda:False)['target'],'POOL')
        self.assertEqual(self.calls,[])
    def test_pool_not_stopped(self):
        self.assertEqual(self.run_case(pool_stopped=lambda:False)['target'],'HOLD')
        self.assertEqual(self.calls,[])
    def test_existing_solo_never_touched(self):
        self.assertEqual(self.run_case(state=lambda _: 'busy')['target'],'HOLD')
        self.assertEqual(self.calls,[])
    def test_revoked_permit(self):
        self.assertEqual(self.run_case(permit=lambda:self.t<.5),dict(target='POOL',reason='permit_lost'))
        self.assertFalse(self.active)
    def test_owner_disappears(self):
        self.assertEqual(self.run_case(owns_slot=lambda:self.t<.5)['target'],'HOLD')
        self.assertFalse(self.active)
    def test_failed_cleanup_blocks_pool(self):
        self.assertEqual(self.run_case(clear=lambda _:False),dict(target='HOLD',reason='cleanup_unconfirmed'))
    def test_lost_response_blocks_pool_even_after_cleanup(self):
        def fail(*a):
            self.active=True
            raise TimeoutError()
        self.assertEqual(self.run_case(run=fail),dict(target='HOLD',reason='systemd_request_uncertain'))
        self.assertFalse(self.active)
    def test_launch_failed_blocks_pool(self):
        self.assertEqual(self.run_case(run=lambda *a:SimpleNamespace(returncode=1))['target'],'HOLD')
    def test_cleanup_claim_not_enough(self):
        self.assertEqual(self.run_case(clear=lambda _:True)['reason'],'cleanup_unconfirmed')
    def test_stop_probe_failure_blocks(self):
        def fail(): raise OSError()
        self.assertEqual(self.run_case(stopped=fail)['target'],'HOLD')
        self.assertEqual(self.calls,[])
    def test_slot_changed_before_submit(self):
        states=iter(['absent','busy'])
        self.assertEqual(self.run_case(state=lambda _:next(states))['reason'],'solo_slot_changed')
        self.assertEqual(self.calls,[])
