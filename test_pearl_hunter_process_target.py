import unittest
from pearl_hunter_process_target import choose, parse_stat, EXE


def row(pid, ppid, exe=EXE):
    return dict(pid=pid,ppid=ppid,start=100,exe=exe)


class ProcessTargetTests(unittest.TestCase):
    def test_tree(self):
        self.assertEqual(choose([row(2,1),row(1,9)])['pid'],1)

    def test_two_roots(self):
        with self.assertRaises(ValueError): choose([row(1,9),row(2,9)])

    def test_wrong_executable(self):
        with self.assertRaises(ValueError): choose([row(1,9,'/tmp/onezerominer')])

    def test_cycle(self):
        with self.assertRaises(ValueError): choose([row(1,9),row(2,3),row(3,2)])

    def test_stat_with_spaces_and_parenthesis(self):
        raw='123 (a ) b) S 42 '+' '.join(['0']*17+['456'])
        self.assertEqual(parse_stat(raw),(123,42,456))
