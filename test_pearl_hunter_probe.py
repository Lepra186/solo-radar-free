import io
import unittest
import urllib.error
from pearl_hunter_probe import probe, schema, LIMIT

class ProbeTests(unittest.TestCase):
    def test_schema_only(self):
        result=probe(("example","https://example.com"),lambda *a,**k: io.BytesIO(b'{"network":{"height":123},"wallet":"private"}'))
        self.assertEqual(result["schema"]["network.height"],"int")
        self.assertNotIn("private",str(result))
        self.assertFalse(result["eligible"])
    def test_invalid_json_and_array(self):
        for body in (b'<html>',b'[]',b'x'*(LIMIT+1)):
            result=probe(("example","https://example.com"),lambda *a,**k: io.BytesIO(body))
            self.assertEqual(result["status"],"unavailable")
            self.assertFalse(result["eligible"])
    def test_http_error(self):
        def fail(*a,**k):
            raise urllib.error.HTTPError("https://example.com",429,"limited",{},None)
        self.assertEqual(probe(("example","https://example.com"),fail)["code"],429)
    def test_schema_rejects_wallet_keys(self):
        self.assertEqual(schema({"prl1"+"a"*60:7,"valid":1}),{"valid":"int"})
