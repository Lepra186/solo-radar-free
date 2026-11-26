import unittest
from types import SimpleNamespace
from pearl_hunter_hive_slot import launch_command, handoff_ready, UNIT, EXE

ARGS = [EXE, '--pool=ru.pearl.herominers.com:1200', '--wallet=solo:prl1example']

def response(state='inactive', pid=0, group='', load='loaded', code=0):
    return SimpleNamespace(returncode=code, stdout=f'LoadState={load}\nActiveState={state}\nMainPID={pid}\nControlGroup={group}\n')

class SlotTests(unittest.TestCase):
    def test_command_is_bounded_and_cgroup_owned(self):
        cmd = launch_command(ARGS, 1710)
        self.assertIn('--property=KillMode=control-group', cmd)
        self.assertIn('--property=RuntimeMaxSec=1710s', cmd)
        self.assertEqual(cmd[-3:], ARGS)
    def test_wrong_target_and_duration(self):
        for args, seconds in ((ARGS,7200), ([EXE,'--pool=other',ARGS[-1]],10), (ARGS[:2],10)):
            with self.assertRaises(ValueError): launch_command(args,seconds)
    def test_empty_unit(self):
        self.assertTrue(handoff_ready(lambda *a: response(load='not-found',code=1)))
    def test_stop_then_verify(self):
        replies=iter([response('active',12,'/solo'),response(),response()])
        calls=[]
        def run(args, timeout):
            calls.append(args); return next(replies)
        self.assertTrue(handoff_ready(run))
        self.assertEqual(calls[1],['/usr/bin/systemctl','stop',UNIT])
    def test_stop_failure_blocks(self):
        replies=iter([response('active',12,'/solo'),response(code=1)])
        self.assertFalse(handoff_ready(lambda *a: next(replies)))
    def test_residual_cgroup_blocks(self):
        self.assertFalse(handoff_ready(lambda *a: response('failed',0,'/solo')))
    def test_unknown_state_blocks(self):
        self.assertFalse(handoff_ready(lambda *a: response('unknown')))
