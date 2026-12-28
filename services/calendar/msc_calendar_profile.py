"""Manual synthetic-only profile of the actual CalendarStore timeline.

No supplied database, arbitrary SQL, host data or external service.
Usage: python -m services.calendar.msc_calendar_profile --events 2400 --limit 200
"""
from __future__ import annotations

from services.system.msc_manual_cli import DiagnosticArgumentParser
from contextlib import closing
import hashlib
import json
import sqlite3
import platform
import re
from pathlib import Path
import tempfile
from time import perf_counter_ns

from services.calendar.msc_calendar_store import CalendarStore
from services.system.msc_local_evidence_labels import labeled_local_evidence

INDEX = "idx_calendar_active_timeline"
PROFILE_SCHEMA = "MSC-CALENDAR-QUERY-PROFILE-1.0"
MAX_EVENTS = 10000
MAX_LIMIT = 500
MAX_REPEATS = 5
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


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



def reproducibility_manifest(events, limit, repeats):
    """Pin bounded synthetic recipe, installed sources and local toolchain."""
    if type(events) is not int or not 3 <= events <= MAX_EVENTS:
        raise ValueError("invalid_fixture_event_count")
    if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
        raise ValueError("invalid_fixture_limit")
    if type(repeats) is not int or not 1 <= repeats <= MAX_REPEATS:
        raise ValueError("invalid_repeat_count")
    # These are the fixed installed source files that implement the fixture
    # and measured path, not arbitrary user-selected paths or a Git claim.
    root=Path(__file__).resolve().parents[2]
    paths=("services/calendar/msc_calendar_profile.py",
           "services/calendar/msc_calendar_store.py",
           "services/storage/msc_sqlite.py",
           "services/storage/msc_ingest_candidates.py",
           "services/system/msc_local_evidence_labels.py",
           "services/system/msc_manual_cli.py")
    return {
        "schema":"MSC-CALENDAR-PROFILE-MANIFEST-1.0",
        "fixture_recipe_revision":1,
        "seed":"deterministic_ascending_indices_v1",
        "events":events,"limit":limit,"repeat_count":repeats,
        "environment":{"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
                       "system":platform.system(),"machine":platform.machine()},
        "command":["python","-m","services.calendar.msc_calendar_profile",
                   "--events",str(events),"--limit",str(limit),"--repeat",str(repeats)],
        "source_sha256":{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in paths},
        "git_commit_verified":False,
    }


def _manifest_digest(manifest):
    return hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(",",":"),
                                    ensure_ascii=True).encode("ascii")).hexdigest()


def _stable_projection(result):
    return {key:{name:result[key][name] for name in
                 ("rows_returned","ordered_id_sha256","root_query_plan",
                  "native_select_count","native_vm_steps")}
            for key in ("baseline","candidate")}


def repeat_profile(events, limit, repeats, expected_sha=None):
    manifest=reproducibility_manifest(events,limit,repeats)
    digest=_manifest_digest(manifest)
    if expected_sha is not None and (type(expected_sha) is not str or not SHA256_RE.fullmatch(expected_sha) or expected_sha!=digest):
        return {"schema":PROFILE_SCHEMA,"status":"held","reason":"manifest_pin_mismatch",
                "manifest":manifest,"manifest_sha256":digest,"fixture_runs":0,
                **labeled_local_evidence("calendar_profile")},2
    results=[profile(events,limit) for _ in range(repeats)]
    baseline=_stable_projection(results[0])
    stable=all(_stable_projection(r)==baseline and r["result_parity"] and
               r["candidate_index_observed"] for r in results)
    timings={key:{"min_ns":min(r[key]["instrumented_elapsed_ns"] for r in results),
                  "max_ns":max(r[key]["instrumented_elapsed_ns"] for r in results)}
             for key in ("baseline","candidate")}
    result={**results[0],"status":("comparable" if repeats>1 else "single_sample") if stable else "held",
            "reproducibility":{"manifest":manifest,"manifest_sha256":digest,
                               "independent_pin_matched":expected_sha is not None,
                               "fixture_runs":repeats,"comparison_performed":repeats>1,
                               "stable_metrics_match":stable if repeats>1 else None,
                               "instrumented_timing_range":timings,
                               "per_run_stable_metrics":[_stable_projection(r) for r in results]}}
    return result,0 if stable else 2


def main(argv=None):
    parser=DiagnosticArgumentParser(prog="msc-calendar-profile", description=__doc__)
    parser.add_argument("--events",type=int,default=2400)
    parser.add_argument("--limit",type=int,default=200)
    parser.add_argument("--repeat",type=int,default=1)
    parser.add_argument("--expected-manifest-sha256")
    args=parser.parse_args(argv)
    try:
        result,code=repeat_profile(args.events,args.limit,args.repeat,args.expected_manifest_sha256)
    except ValueError as exc:
        parser.error(str(exc))
    except OSError:
        parser.error("fixture_source_or_storage_unavailable")
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    return code


if __name__=="__main__":
    raise SystemExit(main())
