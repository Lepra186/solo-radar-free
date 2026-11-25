import json
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_executor import publish
from pearl_hunter_plan import State
from pearl_hunter_report import render

class ExecutorTests(unittest.TestCase):
    def test_restart_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            for now in (100,200):
                r=publish(d,now,State(2,now,True,True),1,2)
                self.assertEqual(r["action"],"PROPOSE_POOL")
                self.assertFalse(r["live"])
                self.assertEqual(json.loads((Path(d)/"advice.json").read_text()),r)
    def test_unknown_sheet(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(publish(d,100,State(3,100,True,True),1,2)["action"],"HOLD")
    def test_report_redacts_unknown_data(self):
        s=render({"sources":[{"source":"Peryn","status":"invalid","token":"secret"},{"source":"secret"}]})
        self.assertIn("Peryn",s)
        self.assertNotIn("secret",s)
        self.assertIn("отключены",s)
