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

    def test_hybrid_format_single_use(self):
        from pearl_hunter_one_shot import take_session
        boot='12345678-1234-1234-1234-123456789abc'
        plan='a'*64
        p=dict(kind='HYBRID',boot=boot,plan=plan,issued=100,
               expires=160,hard_stop=4300,window=4320)
        put(self.root,'permit.json',p)
        self.assertEqual(take_session(self.root,boot,130,plan,allow_hybrid=True),(4140,p))
        self.assertIsNone(take_session(self.root,boot,130,plan,allow_hybrid=True))

    def test_hybrid_format_requires_explicit_consumer(self):
        from pearl_hunter_one_shot import take_session
        boot='12345678-1234-1234-1234-123456789abc'
        plan='a'*64
        p=dict(kind='HYBRID',boot=boot,plan=plan,issued=100,
               expires=160,hard_stop=4300,window=4320)
        put(self.root,'permit.json',p)
        self.assertFalse(take(self.root,boot,130,plan))
        self.assertIsNone(take_session(self.root,boot,130,plan,allow_hybrid=True))

    def test_hybrid_expired_consumed(self):
        from pearl_hunter_one_shot import take_session
        boot='12345678-1234-1234-1234-123456789abc'
        plan='a'*64
        put(self.root,'permit.json',dict(kind='HYBRID',boot=boot,plan=plan,
            issued=100,expires=160,hard_stop=4300,window=4320))
        self.assertIsNone(take_session(self.root,boot,161,plan,allow_hybrid=True))
        self.assertFalse((self.root/'permit.json').exists())
