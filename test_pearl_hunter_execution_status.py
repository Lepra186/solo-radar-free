import sqlite3
import tempfile
import unittest
from pathlib import Path
from pearl_hunter_execution_status import plan_text

class ExecutionStatusTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root=Path(d.name); self.path=self.root/'hybrid-execution.sqlite3'
    def create(self,start=None):
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE hybrid_slots(slot INTEGER,due INTEGER,start INTEGER,end INTEGER,reason TEXT)')
            db.execute('INSERT INTO hybrid_slots VALUES (?,?,?,?,?)',(86400,90000,start,None,None))
    def test_no_database_created(self):
        self.assertIn('не создано',plan_text(self.root,86400))
        self.assertFalse(self.path.exists())
    def test_future_schedule(self):
        self.create(); self.assertIn('06:00:00 по Тюмени (01:00:00 UTC)',plan_text(self.root,86400))
    def test_due_not_running(self):
        self.create(); self.assertIn('ожидается',plan_text(self.root,90000))
    def test_reserved_not_confirmed(self):
        self.create(90000); self.assertIn('проверяются отдельно',plan_text(self.root,90001))
    def test_old_slot(self):
        self.create(); self.assertIn('новое окно',plan_text(self.root,129600))
    def test_bad_database(self):
        self.path.write_text('bad'); self.assertIn('недоступны',plan_text(self.root,86400))
