import unittest
from pearl_hunter_fault_test import worker_owner, owner_ok, LAB, EXE

class FaultTests(unittest.TestCase):
    def test_exact_worker(self):
        args=['/usr/bin/python3','-B',str(LAB/'pearl_hunter_owned_slot.py'),'123','456','boot','120','--',EXE,'--pool=example']
        self.assertEqual(worker_owner(args,'boot'),(123,456))
        for i,v in ((0,'python'),(2,'other'),(3,'1'),(5,'wrong'),(6,'7200'),(8,'other')):
            bad=args.copy(); bad[i]=v
            with self.assertRaises(ValueError): worker_owner(bad,'boot')
    def test_exact_owner(self):
        args=['/usr/bin/python3','-B',str(LAB/'pearl_hunter_one_shot.py'),'hook','123','log']
        self.assertTrue(owner_ok(args))
        for i,v in ((2,'other'),(3,'arm')):
            bad=args.copy(); bad[i]=v
            self.assertFalse(owner_ok(bad))
