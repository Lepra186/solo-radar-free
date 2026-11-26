import tempfile
import unittest
from pathlib import Path
from pearl_hunter_one_shot import take, put, locked, digest, WRAPPER

class OneShotTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root=Path(d.name)
    def permit(self, **kw):
        d=dict(boot='boot',issued=100,expires=280,plan='plan'); d.update(kw)
        put(self.root,'permit.json',d)
    def test_single_use(self):
        self.permit(); self.assertTrue(take(self.root,'boot',110,'plan'))
        self.assertFalse(take(self.root,'boot',110,'plan'))
    def test_wrong_boot_expired_or_drift(self):
        for b,n,p in [('other',110,'plan'),('boot',281,'plan'),('boot',99,'plan'),('boot',110,'changed')]:
            self.permit(); self.assertFalse(take(self.root,b,n,p)); self.assertFalse((self.root/'permit.json').exists())
    def test_long_permit_rejected(self):
        self.permit(expires=999); self.assertFalse(take(self.root,'boot',110,'plan'))
    def test_lock(self):
        with locked(self.root):
            with self.assertRaises(BlockingIOError):
                with locked(self.root): pass
    def test_digest(self):
        self.assertNotEqual(digest(['ab','c']),digest(['a','bc']))
    def test_wrapper_syntax(self):
        import subprocess
        subprocess.run(['bash','-n'],input=WRAPPER,check=True)
