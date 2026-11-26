import tempfile
import unittest
from pathlib import Path
from pearl_hunter_hive_hook import change, gate, ORIGINAL, WRAPPER

STOCK = b'#!/usr/bin/env bash\n\n. h-manifest.conf\n\n'+ORIGINAL+b'\n'

class HookTests(unittest.TestCase):
    def test_install_restore_exact(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); f=p/'h-run.sh'; f.write_bytes(STOCK); f.chmod(0o755)
            self.assertEqual(change(p,'check'),'STOCK_POOL_HOOK')
            self.assertEqual(change(p,'install'),'POOL_ONLY_INSTALLED')
            self.assertEqual(f.read_bytes(),WRAPPER)
            self.assertEqual(change(p,'install'),'POOL_ONLY_INSTALLED')
            self.assertEqual(change(p,'restore'),'RESTORED')
            self.assertEqual(f.read_bytes(),STOCK)
            self.assertEqual(f.stat().st_mode & 0o777,0o755)
    def test_unknown_hook_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); f=p/'h-run.sh'; f.write_bytes(b'unknown')
            with self.assertRaises(ValueError): change(p,'install')
            self.assertEqual(f.read_bytes(),b'unknown')
    def test_bad_backup_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); f=p/'h-run.sh'; f.write_bytes(STOCK)
            (p/'h-run.pearl-original.sh').write_bytes(b'unknown')
            with self.assertRaises(ValueError): change(p,'install')
            self.assertEqual(f.read_bytes(),STOCK)
    def test_gate_only_clear_and_no_miner(self):
        self.assertTrue(gate(lambda:'absent',lambda:[]))
        self.assertFalse(gate(lambda:'busy',lambda:[]))
        self.assertFalse(gate(lambda:'clear',lambda:[1]))
        states=iter(['absent','busy'])
        self.assertFalse(gate(lambda:next(states),lambda:[]))
    def test_gate_error(self):
        def fail(): raise OSError()
        self.assertFalse(gate(fail,lambda:[]))

    def test_stock_variable_spellings(self):
        from pearl_hunter_hive_hook import original_ok
        alternate = STOCK.replace(b'${CUSTOM_LOG_BASENAME}', b'$CUSTOM_LOG_BASENAME').replace(b'${CUSTOM_API_PORT}', b'$CUSTOM_API_PORT').replace(b'$CUSTOM_NAME.conf',b'${CUSTOM_NAME}.conf')
        self.assertTrue(original_ok(alternate))
        self.assertFalse(original_ok(alternate+b'echo unexpected\n'))
        self.assertFalse(original_ok(alternate.replace(b'$CUSTOM_API_PORT',b'$CUSTOM_API_PORT_OTHER')))
