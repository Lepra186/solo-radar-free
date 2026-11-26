import unittest
import tempfile
from pathlib import Path
from pearl_hunter_process_lab import rehearse, launch, observed, stop

class ProcessLabTests(unittest.TestCase):
    def test_transitions(self):
        r=rehearse()
        self.assertEqual(r['transitions'],['POOL','SOLO','POOL'])
        self.assertTrue(r['dummy_process_stopped'])
        self.assertFalse(r['live'])
        self.assertFalse(r['real_miner_restart_tested'])

    def test_bad_config(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'active.conf'; p.write_text('invalid')
            child=launch(p)
            try:
                with self.assertRaises(RuntimeError): observed(child)
            finally:
                stop(child)
            self.assertIsNotNone(child.poll())
