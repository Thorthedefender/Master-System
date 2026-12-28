import sqlite3
import json
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import datetime,timezone
from services.fabric.msc_planning_fairness import DDL,choose,nominate
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def row(cid,seq,tier=1,project="p",aged=False):
    return {"cycle_id":cid,"revision_sha256":cid,"scope_sha256":"s","project_sha256":project,
            "review_receipt_sha256":"review","sequence":seq,"base_tier":tier,"aged":aged}
class FairnessTests(unittest.TestCase):
    def test_safety_never_displaced_by_age(self):
        self.assertEqual(choose([row("old",1,3,aged=True),row("safe",2,0)],{})["cycle_id"],"safe")
    def test_aged_normal_work_precedes_new_normal_work(self):
        self.assertEqual(choose([row("old",1,3,aged=True),row("new",2)],{})["cycle_id"],"old")
    def test_unaged_discretionary_does_not_jump_priority(self):
        self.assertEqual(choose([row("old",1,3),row("new",2)],{})["cycle_id"],"new")
    def test_least_recent_project(self):
        self.assertEqual(choose([row("a",1,project="p"),row("b",2,project="q")],{"p":7,"q":1})["cycle_id"],"b")
    def test_sustained_ordinary_arrivals(self):
        old=row("old",1,3,aged=True)
        for n in range(2,60):
            self.assertEqual(choose([old,row(str(n),n)],{})["cycle_id"],"old")
    def test_duplicate_batch_denied(self):
        with self.assertRaises(ValueError):choose([row("a",1),row("a",2)],{})
    def test_duplicate_or_invalid_causal_sequence_denied(self):
        for rows in ([row('a',1),row('b',1)],[row('a',True)],[row('a',0)]):
            with self.assertRaises(ValueError):choose(rows,{})
    def test_persistent_nomination_no_duplicate(self):
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(DDL);con.execute("BEGIN IMMEDIATE")
            rows=[row("a",1),row("b",2)]
            self.assertEqual(nominate(con,rows,NOW)["cycle_id"],"a")
            self.assertEqual(nominate(con,rows,NOW)["cycle_id"],"b")
            self.assertEqual(nominate(con,rows,NOW)["status"],"no_new_review_nomination")
    def test_saved_project_change_and_resealed_service_claim_denied(self):
        with sqlite3.connect(':memory:') as con:
            con.execute('CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)');con.executescript(DDL);con.execute('BEGIN IMMEDIATE')
            r=nominate(con,[row('a',1)],NOW)
            with self.assertRaises(PermissionError):nominate(con,[row('a',1,project='q')],NOW)
            r['actual_service_verified']=True;r['nomination_sha256']=digest({k:v for k,v in r.items() if k!='nomination_sha256'})
            con.execute('UPDATE cognitive_fair_review_nominations SET receipt_json=?',(json.dumps(r),))
            with self.assertRaises(ValueError):nominate(con,[row('a',1)],NOW)
    def test_corruption_fails_closed(self):
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(DDL);con.execute("BEGIN IMMEDIATE")
            nominate(con,[row("a",1)],NOW)
            con.execute("UPDATE cognitive_fair_review_nominations SET receipt_json='{}'")
            with self.assertRaises(ValueError):nominate(con,[row("a",1)],NOW)

    def test_nomination_clock_regression_blocks_new_work(self):
        from datetime import timedelta
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(DDL);con.execute("BEGIN IMMEDIATE")
            nominate(con,[row("a",1)],NOW)
            with self.assertRaises(PermissionError):nominate(con,[row("b",2)],NOW-timedelta(seconds=1))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM cognitive_fair_review_nominations").fetchone()[0],1)

    def test_native_sequence_cannot_be_reused_across_batches(self):
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(DDL);con.execute("BEGIN IMMEDIATE")
            nominate(con,[row("a",1)],NOW)
            with self.assertRaisesRegex(ValueError,"causal_sequence_reused"):nominate(con,[row("b",1)],NOW)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM cognitive_fair_review_nominations").fetchone()[0],1)

    def test_invalid_service_history_denied(self):
        for history in ({"p":True},{"p":-1},{"p":"1"}):
            with self.assertRaises(ValueError):choose([row("a",1)],history)
