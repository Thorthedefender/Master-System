import sqlite3
import unittest
from services.fabric import msc_source_withdrawal as w
from services.fabric.msc_context_manifest import ContextHold

class SourceRegistryReadFixture(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(':memory:')
        self.addCleanup(self.con.close)
        self.con.executescript('CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);'+w.DDL)
        self.k=w.key('memory','fixture')
    def test_absent_valid_key(self):
        self.assertIsNone(w.load(self.con,self.k))
        w.require_keys(self.con,[self.k])
    def test_orphan_fixture_tombstone_holds(self):
        self.con.execute('INSERT INTO cognitive_source_withdrawal_tombstones VALUES(?,?)',(self.k,'0'*64))
        with self.assertRaises(ContextHold):
            w.require_keys(self.con,[self.k])
