import sqlite3
import unittest
from services.fabric.msc_autonomy_atomic import atomic

class AtomicTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE effects(value TEXT)")
    def test_requires_outer_transaction(self):
        @atomic
        def write(con):
            con.execute("INSERT INTO effects VALUES('inner')")
        with self.assertRaises(RuntimeError):write(self.con)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM effects").fetchone()[0],0)
    def test_failure_preserves_outer_work(self):
        @atomic
        def write(con):
            con.execute("INSERT INTO effects VALUES('inner')")
            raise ValueError("fixture")
        self.con.execute("INSERT INTO effects VALUES('outer')")
        with self.assertRaises(ValueError):write(self.con)
        self.assertEqual(self.con.execute("SELECT value FROM effects").fetchall(),[("outer",)])
        self.assertTrue(self.con.in_transaction)
    def test_nested_success_rolls_back_with_outer_failure(self):
        @atomic
        def inner(con):
            con.execute("INSERT INTO effects VALUES('inner')")
        @atomic
        def outer(con):
            inner(con)
            raise RuntimeError("fixture")
        self.con.execute("BEGIN")
        with self.assertRaises(RuntimeError):outer(self.con)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM effects").fetchone()[0],0)
        self.assertTrue(self.con.in_transaction)
    def test_success_does_not_commit(self):
        @atomic
        def write(con):
            con.execute("INSERT INTO effects VALUES('inner')")
            return 7
        self.con.execute("BEGIN")
        self.assertEqual(write(self.con),7)
        self.con.rollback()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM effects").fetchone()[0],0)
