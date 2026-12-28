"""Source-pinned SQL-only witness; deliberately does not import cognitive runtime."""
import ast
import sqlite3
import tempfile
import unittest
from pathlib import Path

SOURCE=Path(__file__).parents[1]/"services/fabric/msc_cognitive_cycle.py"
CYCLE_INSERT="INSERT INTO cognitive_causal_sequence(operation_id,operation,parent_cycle_id) VALUES(?,'cycle',NULL)"
FEEDBACK_INSERT="INSERT INTO cognitive_causal_sequence(operation_id,operation,parent_cycle_id) VALUES(?,'feedback',?)"
RECENT="SELECT c.*, s.sequence AS causal_sequence FROM cognitive_cycles c LEFT JOIN cognitive_causal_sequence s ON s.operation_id=c.cycle_id AND s.operation='cycle' ORDER BY (s.sequence IS NULL), s.sequence DESC, c.created_at DESC, c.cycle_id LIMIT ?"

class CausalSqlWitness(unittest.TestCase):
    def setUp(self):
        source=ast.parse(SOURCE.read_text())
        literals=[n.value for n in ast.walk(source) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
        for sql in (CYCLE_INSERT,FEEDBACK_INSERT,RECENT):
            self.assertIn(sql,literals)
        ddl=next(x for x in literals if "CREATE TABLE IF NOT EXISTS cognitive_causal_sequence (" in x)
        # Only two reviewed CREATE TABLE declarations, not an arbitrary script.
        statements=[x.strip() for x in ddl.split(";")]
        self.ddl=[next(x for x in statements if x.startswith("CREATE TABLE IF NOT EXISTS "+name+" ("))
                  for name in ("cognitive_cycles","cognitive_causal_sequence")]
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"fixture.db"
        with sqlite3.connect(self.path) as c:
            for statement in self.ddl:c.execute(statement)
    def insert(self,c,name,wall):
        c.execute("INSERT INTO cognitive_cycles VALUES(?,?,?,?,?,?)",(name,"fixture","{}","{}","{}",wall))
        return c.execute(CYCLE_INSERT,(name,)).lastrowid
    def test_equal_and_backward_times_do_not_order_native_rows(self):
        with sqlite3.connect(self.path) as c:
            self.assertLess(self.insert(c,"a","2027-01-02T00:00:00Z"),self.insert(c,"b","2027-01-02T00:00:00Z"))
            third=self.insert(c,"c","2027-01-01T00:00:00Z")
            feedback=c.execute(FEEDBACK_INSERT,("feedback-c","c")).lastrowid
            self.assertGreater(feedback,third)
            self.assertEqual(c.execute("SELECT parent_cycle_id FROM cognitive_causal_sequence WHERE operation_id='feedback-c'").fetchone()[0],"c")
        with sqlite3.connect(self.path) as reopened:
            self.assertEqual([r[0] for r in reopened.execute(RECENT,(3,))],["c","b","a"])
    def test_interrupted_writes_and_legacy_unsequenced_rows(self):
        with sqlite3.connect(self.path) as c:
            self.insert(c,"a","2027-01-01T00:00:00Z")
            c.execute("INSERT INTO cognitive_cycles VALUES(?,?,?,?,?,?)",
                      ("legacy","fixture","{}","{}","{}","2099-01-01T00:00:00Z"))
        with self.assertRaises(RuntimeError):
            with sqlite3.connect(self.path) as c:
                self.insert(c,"interrupted","2027-01-03T00:00:00Z")
                raise RuntimeError("fixture interruption")
        with sqlite3.connect(self.path) as c:
            self.assertEqual([r[0] for r in c.execute(RECENT,(10,))],["a","legacy"])
            self.assertIsNone(c.execute("SELECT sequence FROM cognitive_causal_sequence WHERE operation_id='interrupted'").fetchone())
            self.assertEqual(c.execute(RECENT,(10,)).fetchall()[-1][-1],None)
