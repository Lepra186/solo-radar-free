import subprocess
import sys
import time
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_handoff import handoff
from pearl_hunter_child_executor import UnsafeStop, run_slot, group_exists

ARGS = [sys.executable, '-c', 'pass']


class HandoffTests(unittest.TestCase):
    def run_case(self, **kw):
        args = dict(owns_slot=lambda: True, stopped=lambda: False,
                    pool_runner=lambda a: 0)
        args.update(kw)
        return handoff(ARGS, ARGS, lambda: False, time.monotonic()+1, **args)

    def test_default_pool_launch(self):
        called=[]
        r=self.run_case(pool_runner=lambda a: called.append(a) or 0)
        self.assertEqual(called,[ARGS])
        self.assertEqual(r['reason'],'authorization_missing')

    def test_no_slot_no_launch(self):
        def fail(*a,**k): self.fail('unexpected launch')
        r=self.run_case(owns_slot=lambda: False,solo_runner=fail,pool_runner=fail)
        self.assertEqual(r['status'],'blocked')

    def test_unsafe_stop_no_second_miner(self):
        def fail(*a,**k): raise UnsafeStop('not stopped')
        with self.assertRaises(UnsafeStop):
            self.run_case(solo_runner=fail,pool_runner=lambda a:self.fail('second miner'))

    def test_operator_stop(self):
        r=self.run_case(solo_runner=lambda *a,**k:('STOP','operator_stop'),
                        pool_runner=lambda a:self.fail('unexpected pool'))
        self.assertEqual(r['status'],'stopped')

    def test_lost_slot(self):
        calls=iter([True,False])
        r=self.run_case(owns_slot=lambda:next(calls),pool_runner=lambda a:self.fail('unexpected pool'))
        self.assertEqual(r['status'],'blocked')

    def test_actual_sequential_processes(self):
        with tempfile.TemporaryDirectory() as d:
            marker=Path(d)/'pool'
            pool=[sys.executable,'-c','from pathlib import Path; import sys; Path(sys.argv[1]).write_text("POOL")',str(marker)]
            solo=[sys.executable,'-c','import time; time.sleep(20)']
            children=[]
            def launch(*a,**k):
                child=subprocess.Popen(*a,**k); children.append(child); return child
            def runner(*a,**k): return run_slot(*a,**k,launch=launch)
            def pool_runner(args):
                self.assertIsNotNone(children[0].poll())
                self.assertFalse(group_exists(children[0].pid))
                return subprocess.call(args)
            r=handoff(pool,solo,lambda:True,time.monotonic()+0.2,
                      owns_slot=lambda:True,stopped=lambda:False,
                      solo_runner=runner,pool_runner=pool_runner)
            self.assertEqual(r['pool_exit_code'],0)
            self.assertEqual(marker.read_text(),'POOL')
