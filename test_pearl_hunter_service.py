import unittest
from pearl_hunter_service import step

class ServiceTests(unittest.TestCase):
    def test_archive_then_notify(self):
        calls=[]
        def collect(d):
            calls.append("archive")
            return {"live":False,"signal":"POOL"}
        def notify(r):
            calls.append("notify")
            return True
        self.assertTrue(step(".",collect,notify)["notification_ok"])
        self.assertEqual(calls,["archive","notify"])
    def test_unsafe_report_not_sent(self):
        r=step(".",lambda d:{"live":True,"signal":"SOLO"},lambda r:self.fail("sent"))
        self.assertEqual(r["signal"],"POOL")
        self.assertFalse(r["live"])
    def test_notification_failure_isolated(self):
        def fail(r):
            raise RuntimeError("secret")
        r=step(".",lambda d:{"live":False,"signal":"POOL"},fail)
        self.assertFalse(r["notification_ok"])
        self.assertNotIn("secret",str(r))
