"""Manual fixed synthetic allocation profile of the CalendarStore timeline.

Run baseline and candidate in separate Linux Python processes. Each creates
its own private fixture, measures actual allocation/RSS, and hashes the
complete ordered projection. No caller-supplied database or output path.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import platform
import tempfile
import tracemalloc

from services.calendar.msc_calendar_store import CalendarStore
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA = "MSC-CALENDAR-ALLOCATION-PROFILE-1.0"
MAX_ROWS = 2000
RECIPE_REVISION = 1


class _BaselineStore(CalendarStore):
    def _timeline_rows(self, c, sql, args):
        # Exact prior production implementation, solely for fixture comparison.
        return [self._event_detail(c, row) for row in c.execute(sql, tuple(args)).fetchall()]


def _seed(store, count):
    """Fixed rows with nontrivial decoded metadata, seeded via a generator."""
    meta = json.dumps({"training_tags": [f"fixture-tag-{i:03d}-" + "a" * 48 for i in range(96)],
                       "training_flags": {"reviewed": True, "scope": "synthetic"}})
    with closing(store.connect()) as c, c:
        c.execute("INSERT INTO calendars VALUES (?,?,?,?,?,?,?,?)",
                  ("fixture-calendar", "fixture-owner", "Training", "UTC", "active", "{}", "2030-01-01", "2030-01-01"))
        c.executemany("INSERT INTO events VALUES (" + ",".join("?" for _ in range(21)) + ")",
            ((f"fixture-{i:08d}", "fixture-calendar", "fixture-owner", "event", "Training item", "",
              f"2030-01-{1+i%28:02d}T12:00:00+00:00", None, 0, "UTC", None, None,
              "confirmed", "fixture", f"fixture-ref:{i}", None, 1.0, meta, None, "2030-01-01", "2030-01-01")
             for i in range(count)))
    return len(meta.encode())


def _peak_rss():
    if platform.system() != "Linux":
        return None
    try:
        import resource
        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(value) * 1024 if value > 0 else None
    except (ImportError, OSError, ValueError):
        return None


def _digest(rows):
    digest = hashlib.sha256()
    for row in rows:
        data = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


def measure(mode, count=1600):
    if mode not in ("baseline", "candidate") or type(mode) is not str:
        raise ValueError("invalid_fixture_mode")
    if type(count) is not int or not 1 <= count <= MAX_ROWS:
        raise ValueError("invalid_fixture_rows")
    if tracemalloc.is_tracing():
        raise ValueError("allocation_tracing_already_active")
    with tempfile.TemporaryDirectory(prefix="msc-calendar-alloc-") as temp:
        store = (_BaselineStore if mode == "baseline" else CalendarStore)(Path(temp) / "synthetic.sqlite3")
        metadata_bytes = _seed(store, count)
        before = _peak_rss()
        tracemalloc.start()
        try:
            rows = store.timeline(person_id="fixture-owner", limit=count)
            current, peak = tracemalloc.get_traced_memory()
            after = _peak_rss()
        finally:
            tracemalloc.stop()
        digest = _digest(rows)
        return {"schema": SCHEMA, **labeled_local_evidence("calendar_allocation_profile"),
                "status": "measured" if before is not None and after is not None and len(rows) == count else "held",
                "mode": mode, "fixture_recipe_revision": RECIPE_REVISION, "fixture_rows": count,
                "metadata_bytes_per_row": metadata_bytes, "rows_returned": len(rows),
                "complete_ordered_projection_sha256": digest, "traced_current_bytes": current,
                "traced_peak_bytes": peak, "process_peak_rss_before_bytes": before,
                "process_peak_rss_after_bytes": after, "rss_is_process_lifetime_highwater": True,
                "allocation_trace_instrumented": True, "live_host_verified": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("baseline", "candidate"))
    parser.add_argument("--rows", default=1600, type=int)
    args = parser.parse_args(argv)
    try:
        report = measure(args.mode, args.rows)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "measured" else 2


if __name__ == "__main__":
    raise SystemExit(main())
