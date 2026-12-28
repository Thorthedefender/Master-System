"""PR37-457: measured calendar index and historical fixture migration."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.calendar.msc_calendar_store import CalendarStore

QUERY = """SELECT * FROM events WHERE person_id=? AND status!='superseded'
            AND start_at>=? AND start_at<=? ORDER BY start_at,event_id LIMIT ?"""
ARGS = ("fixture-owner","2030-01-01","2030-12-31",200)
INDEX = "idx_calendar_active_timeline"

def seed(con, cal_id, count=2400, offset=0):
    rows=[]
    for i in range(offset,offset+count):
        rows.append((f"event-{i:08d}",cal_id,"fixture-owner","event","Training item","",
            f"2030-01-{1+i%28:02d}T12:00:00+00:00",None,0,"UTC",None,None,
            "superseded" if i%3==0 else "confirmed","fixture",f"training:{i}",
            None,1.0,"{}",None,"2030-01-01","2030-01-01"))
    con.executemany("INSERT INTO events VALUES ("+",".join("?" for _ in rows[0])+")",rows)

class CalendarTimelineIndexTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"fixture.db"
        self.store=CalendarStore(self.path)
        self.cal=self.store.create_calendar(person_id="fixture-owner",name="Training",timezone="UTC")
        with closing(self.store.connect()) as con,con:
            # Model historical schema, not a live downgrade.
            con.execute("DROP INDEX "+INDEX)
            seed(con,self.cal["calendar_id"])

    def test_historical_reopen_adds_measured_index_without_data_change(self):
        with closing(self.store.connect()) as con:
            oldplan=[r[3] for r in con.execute("EXPLAIN QUERY PLAN "+QUERY,ARGS)]
            original=con.execute("SELECT * FROM events ORDER BY event_id").fetchall()
            before=[r["event_id"] for r in con.execute(QUERY,ARGS)]
        reopened=CalendarStore(self.path)
        with closing(reopened.connect()) as con:
            newplan=[r[3] for r in con.execute("EXPLAIN QUERY PLAN "+QUERY,ARGS)]
            after=[r["event_id"] for r in con.execute(QUERY,ARGS)]
            self.assertEqual(con.execute("SELECT * FROM events ORDER BY event_id").fetchall(),original)
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertTrue(any("TEMP B-TREE" in row for row in oldplan),oldplan)
        self.assertTrue(any(INDEX in row for row in newplan),newplan)
        self.assertFalse(any("TEMP B-TREE" in row for row in newplan),newplan)
        self.assertEqual(after,before)
        self.assertEqual([r["event_id"] for r in reopened.timeline(person_id=ARGS[0],
            start_at=ARGS[1],end_at=ARGS[2],limit=ARGS[3])],before)

    def test_index_idempotent_reopen_and_write_parity(self):
        reopened=CalendarStore(self.path)
        CalendarStore(self.path)
        with closing(reopened.connect()) as con,con:
            indexes=[r["name"] for r in con.execute("PRAGMA index_list(events)")]
            self.assertEqual(indexes.count(INDEX),1)
            self.assertIn("idx_calendar_event_time",indexes)
            original=con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            seed(con,self.cal["calendar_id"],count=80,offset=2400)
        with closing(reopened.connect()) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM events").fetchone()[0],original+80)
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(),[])
            rows=con.execute(QUERY,ARGS).fetchall()
            self.assertTrue(all(row["status"]!="superseded" for row in rows))
            self.assertEqual([(r["start_at"],r["event_id"]) for r in rows],
                             sorted((r["start_at"],r["event_id"]) for r in rows))

    def test_measured_vm_query_savings_and_insert_cost(self):
        metrics={}
        expected=None
        for indexed in (False,True):
            db=CalendarStore(self.path.parent / ("candidate.db" if indexed else "baseline.db"))
            cal=db.create_calendar(person_id="fixture-owner",name="Training",timezone="UTC")
            with closing(db.connect()) as con,con:
                if not indexed:
                    con.execute("DROP INDEX "+INDEX)
                seed(con,cal["calendar_id"])
                def meter(operation):
                    steps=0
                    def count():
                        nonlocal steps
                        steps+=1
                        return 0
                    con.set_progress_handler(count,1)
                    try:
                        result=operation()
                    finally:
                        con.set_progress_handler(None,0)
                    return steps,result
                query_steps, rows=meter(lambda:con.execute(QUERY,ARGS).fetchall())
                ident=[r["event_id"] for r in rows]
                if expected is None:
                    expected=ident
                else:
                    self.assertEqual(ident,expected)
                insert_steps,_=meter(lambda:seed(con,cal["calendar_id"],count=80,offset=2400))
                pages=con.execute("PRAGMA page_count").fetchone()[0]
                metrics[indexed]=(query_steps,insert_steps,pages)
        before,after=metrics[False],metrics[True]
        self.assertLess(after[0],before[0])
        self.assertGreaterEqual(after[1],before[1])
        self.assertGreaterEqual(after[2],before[2])
        print(f"Calendar synthetic VM steps: query {before[0]} -> {after[0]}; "
              f"80 inserts {before[1]} -> {after[1]}; pages {before[2]} -> {after[2]}")
