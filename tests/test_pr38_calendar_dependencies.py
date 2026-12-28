"""Synthetic dependency review and safe retry on the selected Calendar store."""
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from pathlib import Path
from unittest.mock import patch

from services.calendar.msc_calendar_store import CalendarStore

class DependencyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=CalendarStore(Path(self.temp.name)/"fixture.sqlite3")
        self.cal=self.store.create_calendar(person_id="fixture",name="Training",timezone="UTC")
        self.ids=[]
        for name in ("A","B","C"):
            self.ids.append(self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",
                event_kind="task",title=name,start_at="2027-01-02T12:00Z",timezone="UTC",
                source_kind="fixture",source_ref=name)["event_id"])
        self.a,self.b,self.c=self.ids

    def test_chain_cycle_is_held_without_new_dependency(self):
        self.store.add_dependency(self.a,self.b)
        self.store.add_dependency(self.b,self.c)
        with self.assertRaises(ValueError):
            self.store.add_dependency(self.c,self.a)
        self.assertEqual(self.store.get_event(self.c)["dependencies"],[])

    def test_exact_retry_preserves_first_receipt(self):
        first=self.store.add_dependency(self.a,self.b)
        second=self.store.add_dependency(self.a,self.b)
        self.assertEqual(first,second)
        self.assertEqual(len(self.store.get_event(self.a)["dependencies"]),1)

    def test_cancelled_event_is_not_a_new_dependency(self):
        cancelled=self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",
            event_kind="task",title="Cancelled",start_at="2027-01-02T12:00Z",timezone="UTC",
            source_kind="fixture",source_ref="cancelled",status="cancelled")
        with self.assertRaises((ValueError,KeyError)):
            self.store.add_dependency(self.a,cancelled["event_id"])
        self.assertEqual(self.store.get_event(self.a)["dependencies"],[])

    def test_preview_read_only_and_rechecked(self):
        preview=self.store.preview_dependency(self.a,self.b)
        self.assertEqual(preview["status"],"ready_for_review")
        self.assertEqual(self.store.get_event(self.a)["dependencies"],[])
        self.store.add_dependency(self.b,self.a)
        self.assertEqual(self.store.preview_dependency(self.a,self.b)["status"],"held")
        with self.assertRaises(ValueError):
            self.store.add_dependency(self.a,self.b)

    def test_concurrent_opposing_requests_commit_only_one_edge(self):
        def add(pair):
            try:
                self.store.add_dependency(*pair)
                return "committed"
            except ValueError:
                return "held"
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes=list(executor.map(add,((self.a,self.b),(self.b,self.a))))
        self.assertCountEqual(outcomes,["committed","held"])
        self.assertEqual(len(self.store.get_event(self.a)["dependencies"])+len(self.store.get_event(self.b)["dependencies"]),1)

    def test_shared_acyclic_prerequisite_is_valid(self):
        d=self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",
                event_kind="task",title="D",start_at="2027-01-02T12:00Z",timezone="UTC",
                source_kind="fixture",source_ref="D")["event_id"]
        self.store.add_dependency(self.b,self.c)
        self.store.add_dependency(d,self.c)
        self.store.add_dependency(self.a,self.b)
        self.store.add_dependency(self.a,d)
        self.assertEqual(len(self.store.get_event(self.a)["dependencies"]),2)

    def test_interrupted_dependency_rolls_back(self):
        original=self.store._audit
        def fail(c,event,*a,**kw):
            if event=="DEPENDENCY_ADDED":
                raise RuntimeError("synthetic interruption")
            return original(c,event,*a,**kw)
        with patch.object(self.store,"_audit",side_effect=fail):
            with self.assertRaises(RuntimeError):
                self.store.add_dependency(self.a,self.b)
        self.assertEqual(self.store.get_event(self.a)["dependencies"],[])

if __name__=="__main__":
    unittest.main()
