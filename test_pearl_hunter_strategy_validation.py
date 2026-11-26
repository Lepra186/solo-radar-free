import tempfile
import sqlite3
import unittest
from pathlib import Path
from pearl_hunter_strategy_validation import validate, from_db


def series(scores):
    return [(i*900,i*900+10,s) for i,s in enumerate(scores)]


class ValidationTests(unittest.TestCase):
    def test_constant_never_selects(self):
        r=validate(series([1.0]*130))
        self.assertEqual(r['selected_outcomes'],0)
        self.assertEqual(r['ordinary_next_score'],1)
        self.assertFalse(r['switching_allowed'])

    def test_signal_not_its_own_outcome(self):
        r=validate(series([1.0]*96+[2.0,0.5]))
        self.assertEqual(r['selected_outcomes'],1)
        self.assertEqual(r['selected_next_score'],0.5)
        self.assertEqual(r['ordinary_outcomes'],0)
        self.assertEqual(r['status'],'insufficient_outcomes')

    def test_no_gap_fill(self):
        rows=series([1.0]*96+[2.0,0.5,1.0])
        r=validate(rows[:97]+rows[98:])
        self.assertEqual(r['selected_outcomes'],0)

    def test_last_signal_unscored(self):
        self.assertEqual(validate(series([1.0]*96+[2.0]))['selected_outcomes'],0)

    def test_invalid_order_and_values(self):
        for rows in ([(0,0,1),(0,1,1)],[(0,900,1)],[(0,0,float('nan'))]):
            with self.assertRaises(ValueError): validate(rows)

    def test_read_only_db(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.sqlite3'
            self.assertEqual(from_db(p)['status'],'history_unavailable')
            self.assertFalse(p.exists())
            with sqlite3.connect(p) as db:
                db.execute('CREATE TABLE strategy_history(bucket,stamp,score)')
                db.executemany('INSERT INTO strategy_history VALUES (?,?,?)',series([1.0]*100))
            self.assertEqual(from_db(p)['ordinary_next_score'],1)
