import tempfile
import unittest
from pathlib import Path
from pearl_hunter_archive import save,read,collect

def report(ts):
    return dict(timestamp=ts,live=False,signal="POOL",sources=[])

class ArchiveTests(unittest.TestCase):
    def test_restart_and_retention(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"db"
            save(p,report(1))
            save(p,report(2))
            save(p,report(2))
            self.assertEqual(len(read(p)),2)
            save(p,report(7*86400+2))
            self.assertEqual([r["timestamp"] for r in read(p)],[2,7*86400+2])
    def test_conflict_and_live_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"db"
            save(p,report(1))
            with self.assertRaises(ValueError):
                save(p,dict(report(1),sources=[{}]))
            with self.assertRaises(ValueError):
                save(p,dict(report(2),live=True))
    def test_collect(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(collect(d,lambda p:report(1)),report(1))
            self.assertEqual(read(Path(d)/"snapshots.sqlite3"),[report(1)])
