import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_hive_read import token_from_file,worker_info,safe_summary
from pearl_hunter_plan import State,Lease,plan

class HiveReadTests(unittest.TestCase):
    def test_get_only_and_redacted(self):
        def mock(req,timeout):
            self.assertEqual(req.get_method(),"GET")
            self.assertEqual(req.get_header("Authorization"),"Bearer test")
            return io.BytesIO(json.dumps({"id":2,"stats":{},"wallet":"secret"}).encode())
        result=safe_summary(worker_info(1,2,"test",mock))
        self.assertNotIn("secret",str(result))
        self.assertFalse(result["eligible"])
    def test_wrong_worker(self):
        with self.assertRaises(ValueError):
            worker_info(1,2,"test",lambda *a,**k:io.BytesIO(b'{"id":3}'))
    def test_private_token_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"token"
            p.write_text("test")
            p.chmod(0o644)
            with self.assertRaises(ValueError):
                token_from_file(p)
            p.chmod(0o600)
            self.assertEqual(token_from_file(p),"test")

class PlanTests(unittest.TestCase):
    def test_valid_reservation(self):
        r=plan(100,State(1,100,True,True),1,2,Lease(90,150,100,True),True,100)
        self.assertEqual(r["action"],"PROPOSE_SOLO")
        self.assertFalse(r["live"])
    def test_expired_stale_or_missing_reservation(self):
        for state,lease in [(State(2,100,True,True),None),
                            (State(2,100,True,True),Lease(0,100,100,True)),
                            (State(2,-21,True,True),Lease(90,150,100,True)),
                            (State(2,100,True,True),Lease(90,150,100,False))]:
            self.assertEqual(plan(100,state,1,2,lease,True,100)["action"],"PROPOSE_POOL")
    def test_block_found_and_unknown_sheet(self):
        self.assertEqual(plan(100,State(2,100,True,True),1,2,Lease(90,150,100,True),True,100,True)["action"],"PROPOSE_POOL")
        self.assertEqual(plan(100,State(3,100,True,True),1,2)["action"],"HOLD")
