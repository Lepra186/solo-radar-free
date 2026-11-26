import unittest
from pearl_hunter_restart_check import evaluate

class RestartCheckTests(unittest.TestCase):
    def setUp(self):
        self.before=dict(at=100,identity=[1,20],gpu_ths=[195,195])
        self.root=dict(pid=2,start=30)
        self.rig=dict(observed_at=110,gpu_ths=[190,191])
    def test_healthy_new_process(self):
        self.assertTrue(evaluate(self.before,self.root,self.rig,True,115))
    def test_old_process(self):
        self.assertFalse(evaluate(self.before,dict(pid=1,start=20),self.rig,True,115))
    def test_stale_and_future(self):
        for stamp in (100,116):
            self.assertFalse(evaluate(self.before,self.root,dict(self.rig,observed_at=stamp),True,115))
        self.assertFalse(evaluate(self.before,self.root,self.rig,True,231))
    def test_low_rate_or_wrong_pool(self):
        self.assertFalse(evaluate(self.before,self.root,dict(self.rig,gpu_ths=[195,20]),True,115))
        self.assertFalse(evaluate(self.before,self.root,self.rig,False,115))
