import tempfile
import unittest
from pathlib import Path
from pearl_hunter_controller import cycle, HOLD

class ControllerTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root=Path(d.name); self.calls=[]
    def run_case(self,**kw):
        def mark(k,v):
            def f(): self.calls.append(k); return v
            return f
        params=dict(allowed=lambda:True,arm=mark('arm','armed'),restart=mark('restart',True),recover=mark('recover',(True,True)),restore=mark('restore',True))
        params.update(kw)
        return cycle(self.root,**params)
    def test_disabled(self):
        self.assertEqual(self.run_case(allowed=lambda:False),'disabled')
        self.assertEqual(self.calls,[])
    def test_success(self):
        self.assertEqual(self.run_case(),'pool_recovered')
        self.assertEqual(self.calls,['arm','restart','recover','restore'])
        self.assertFalse((self.root/HOLD).exists())
    def test_waiting(self):
        self.assertEqual(self.run_case(arm=lambda:'waiting_random'),'waiting_random')
        self.assertEqual(self.calls,['restore'])
        self.assertFalse((self.root/HOLD).exists())
    def test_restart_failure_latches(self):
        self.assertEqual(self.run_case(restart=lambda:False),'restart_unconfirmed')
        self.assertEqual(self.run_case(),'hold_requires_inspection')
        self.assertEqual(self.calls,['arm'])
    def test_recovery_failure_no_restore(self):
        self.assertEqual(self.run_case(recover=lambda:(False,False)),'recovery_unconfirmed')
        self.assertEqual(self.calls,['arm','restart'])
        self.assertTrue((self.root/HOLD).exists())
    def test_no_solo_latches_even_after_restore(self):
        self.assertEqual(self.run_case(recover=lambda:(True,False)),'solo_unconfirmed')
        self.assertIn('restore',self.calls)
        self.assertTrue((self.root/HOLD).exists())
    def test_revoked_before_restart(self):
        states=iter([True,True,False])
        self.assertEqual(self.run_case(allowed=lambda:next(states)),'disabled')
        self.assertEqual(self.calls,['arm','restore'])
    def test_error_latches(self):
        def bad(): raise RuntimeError()
        self.assertEqual(self.run_case(arm=bad),'controller_error')
        self.assertTrue((self.root/HOLD).exists())
    def test_restore_failure(self):
        self.assertEqual(self.run_case(restore=lambda:False),'restore_unconfirmed')
        self.assertTrue((self.root/HOLD).exists())
    def test_scope_separates_hive_launch(self):
        from pearl_hunter_controller import restart_command
        self.assertEqual(restart_command(123),['/usr/bin/systemd-run','--scope','--unit=pearl-hunter-hive-launch-123','--','/hive/bin/miner','restart'])
        with self.assertRaises(ValueError): restart_command(0)
    def test_lease_death_and_revocation(self):
        import os
        import subprocess
        from unittest.mock import patch
        from pearl_hunter_controller import lease_alive
        with subprocess.Popen(['/bin/sleep','30']) as child:
            fd=os.pidfd_open(child.pid)
            try:
                with patch('pearl_hunter_controller.enabled',return_value=True):
                    self.assertTrue(lease_alive(fd))
                    child.terminate(); child.wait(timeout=5)
                    self.assertFalse(lease_alive(fd))
                with patch('pearl_hunter_controller.enabled',return_value=False):
                    self.assertFalse(lease_alive(fd))
            finally: os.close(fd)

    def test_commissioning_default_and_symlink(self):
        from pearl_hunter_controller import session_limit
        self.assertEqual(session_limit(self.root),300)
        p=self.root/'hybrid.full'
        p.write_text('HYBRID-FULL\n')
        p.chmod(0o644)
        self.assertEqual(session_limit(self.root),300)
        p.unlink()
        target=self.root/'other'
        target.write_text('HYBRID-FULL\n')
        target.chmod(0o600)
        p.symlink_to(target)
        self.assertEqual(session_limit(self.root),300)

    def test_commissioning_attempt_is_durable_and_single_use(self):
        from pearl_hunter_controller import commissioning_blocked, record_commissioning
        self.assertFalse(commissioning_blocked(self.root,300))
        record_commissioning(self.root)
        self.assertTrue(commissioning_blocked(self.root,300))
        with self.assertRaises(FileExistsError):
            record_commissioning(self.root)
        self.assertFalse(commissioning_blocked(self.root,4140))

    def test_hive_environment_preflight(self):
        from pearl_hunter_controller import hive_environment_ok
        commands={'miner-run':'/hive/bin/miner-run','miner':'/hive/bin/miner','screen':'/usr/bin/screen'}
        self.assertTrue(hive_environment_ok(commands.get))
        for command in commands:
            bad=dict(commands)
            del bad[command]
            self.assertFalse(hive_environment_ok(bad.get))
        self.assertFalse(hive_environment_ok(lambda x:'/tmp/'+x))
