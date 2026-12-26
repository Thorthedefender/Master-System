"""Manual synthetic-only profile of the actual CalendarStore timeline.

No supplied database, arbitrary SQL, host data or external service.
Usage: python -m services.calendar.msc_calendar_profile --events 2400 --limit 200
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import sqlite3
from pathlib import Path
import tempfile
from time import perf_counter_ns

from services.calendar.msc_calendar_store import CalendarStore
from services.system.msc_local_evidence_labels import labeled_local_evidence

INDEX = "idx_calendar_active_timeline"
PROFILE_SCHEMA = "MSC-CALENDAR-QUERY-PROFILE-1.0"
MAX_EVENTS = 10000
MAX_LIMIT = 500


class _FixtureStore(CalendarStore):
    def __init__(self, path):
        self.measuring = False
        self.vm_steps = 0
        self.selects = 0
        super().__init__(path)

    def connect(self):
        con = super().connect()
        if self.measuring:
            def progress():
                self.vm_steps += 1
                return 0
            def trace(sql):
                # Count statements only; never retain or emit substituted SQL.
                if sql.lstrip().upper().startswith("SELECT"):
                    self.selects += 1
            con.set_progress_handler(progress, 1)
            con.set_trace_callback(trace)
        return con


def _seed(store, count):
    cal = store.create_calendar(person_id="fixture-owner", name="Training", timezone="UTC")
    rows = [
        (f"event-{i:08d}", cal["calendar_id"], "fixture-owner", "event", "Training", "",
         f"2030-01-{1+i%28:02d}T12:00:00+00:00", None, 0, "UTC", None, None,
         "superseded" if i%3==0 else "confirmed", "fixture", f"training:{i}",
         None, 1.0, "{}", None, "2030-01-01", "2030-01-01")
        for i in range(count)
    ]
    with closing(store.connect()) as con, con:
        con.executemany("INSERT INTO events VALUES ("+",".join("?" for _ in rows[0])+")", rows)


def _measure(store, scope):
    sql, args = store.timeline_query(**scope)
    with closing(store.connect()) as con:
        plan = [str(r[3]) for r in con.execute("EXPLAIN QUERY PLAN "+sql, args)]
    store.vm_steps = store.selects = 0
    store.measuring = True
    start = perf_counter_ns()
    try:
        rows = store.timeline(**scope)
    finally:
        elapsed = perf_counter_ns() - start
        store.measuring = False
    # Fixture identifiers only; no row content is returned.
    result_digest = hashlib.sha256(json.dumps([r["event_id"] for r in rows],
        separators=(",", ":")).encode()).hexdigest()
    return {"rows_returned": len(rows), "ordered_id_sha256": result_digest,
            "root_query_plan": plan, "native_select_count": store.selects,
            "native_vm_steps": store.vm_steps,"instrumented_elapsed_ns": elapsed}


def profile(events=2400, limit=200):
    if type(events) is not int or not 3 <= events <= MAX_EVENTS:
        raise ValueError("invalid_fixture_event_count")
    if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
        raise ValueError("invalid_fixture_limit")
    with tempfile.TemporaryDirectory(prefix="msc-calendar-profile-") as temp:
        store = _FixtureStore(Path(temp)/"synthetic.sqlite3")
        _seed(store, events)
        scope = {"person_id":"fixture-owner", "start_at":"2030-01-01",
                 "end_at":"2030-12-31", "limit":limit}
        # Only mutate this freshly created disposable fixture.
        with closing(store.connect()) as con,con:
            con.execute("DROP INDEX "+INDEX)
        baseline = _measure(store, scope)
        store._init()
        candidate = _measure(store, scope)
        parity = (baseline["rows_returned"],baseline["ordered_id_sha256"]) == (
            candidate["rows_returned"],candidate["ordered_id_sha256"])
        return {"schema":PROFILE_SCHEMA, "evidence_class":"synthetic_fixture",
                **labeled_local_evidence("calendar_profile"),
                "live_host_verified":False, "host_acceptance_verified":False,
                "fixture_events":events,"limit":limit,"fixture_recipe_revision":1,
                "sqlite_version":sqlite3.sqlite_version,"baseline":baseline,"candidate":candidate,
                "result_parity":parity, "instrumented_timing_is_wall_clock_claim":False,
                "candidate_index_observed":any(INDEX in p for p in candidate["root_query_plan"]),
                "remaining_query_amplification":candidate["native_select_count"] > 1}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events",type=int,default=2400)
    parser.add_argument("--limit",type=int,default=200)
    args=parser.parse_args(argv)
    try:
        result=profile(args.events,args.limit)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    return 0 if result["result_parity"] and result["candidate_index_observed"] else 2


if __name__=="__main__":
    raise SystemExit(main())
