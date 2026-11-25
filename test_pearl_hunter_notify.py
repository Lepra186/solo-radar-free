import io
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_notify import send
class NotifyTests(unittest.TestCase):
    def test_delivery_and_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"token"
            p.write_text("123:abc")
            p.chmod(0o600)
            def mock(req,timeout):
                self.assertEqual(req.get_method(),"POST")
                self.assertNotIn(b"secret",req.data)
                return io.BytesIO(b'{"ok":true}')
            self.assertTrue(send({"secret":"secret"},p,1,mock))
            def fail(*a,**k):
                raise RuntimeError("123:abc")
            self.assertFalse(send({},p,1,fail))
