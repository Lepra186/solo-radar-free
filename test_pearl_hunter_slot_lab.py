import unittest
from pearl_hunter_slot_lab import lab_runner, UNIT

class MappingTests(unittest.TestCase):
    def test_only_lab_unit(self):
        for name in (UNIT, 'ssh.service', 'pearl-slot-lab-123.service'):
            with self.assertRaises(ValueError): lab_runner(name, None)
    def test_mapping(self):
        name='pearl-slot-lab-'+'a'*24+'.service'
        run=lab_runner(name, lambda args, timeout:(args,timeout))
        self.assertEqual(run(['/usr/bin/systemctl','stop',UNIT],20),(['/usr/bin/systemctl','stop',name],20))
        with self.assertRaises(ValueError): run(['/usr/bin/systemctl','stop','ssh.service'],20)
