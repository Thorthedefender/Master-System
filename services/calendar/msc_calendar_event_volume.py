"""Manual bounded synthetic event-volume baseline, no real calendar actions."""
from __future__ import annotations
import argparse
from contextlib import closing
import json
from pathlib import Path
import tempfile
from services.calendar.msc_calendar_store import CalendarStore
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA="MSC-CALENDAR-EVENT-VOLUME-1.0"
MAX_UNIQUE=200
MAX_PASSES=5

def measure(unique=50,passes=3):
    if type(unique) is not int or not 1<=unique<=MAX_UNIQUE:
        raise ValueError("invalid_fixture_unique_count")
    if type(passes) is not int or not 2<=passes<=MAX_PASSES:
        raise ValueError("invalid_fixture_pass_count")
    with tempfile.TemporaryDirectory(prefix="msc-event-volume-") as temp:
        path=Path(temp)/"synthetic.sqlite3"
        store=CalendarStore(path)
        calendar=store.create_calendar(person_id="fixture",name="Training",timezone="UTC")
        snapshots=[]
        occurrences=duplicates=0
        for n in range(passes):
            for i in range(unique):
                # Direct ordinary synthetic store call. No external calendar.
                row=store.add_event(calendar_id=calendar["calendar_id"],person_id="fixture",
                     event_kind="event",title="Training item",
                     start_at=f"2030-01-{1+i%28:02d}T12:00:00+00:00",timezone="UTC",
                     source_kind="fixture",source_ref=f"fixture-event-{i:04d}")
                occurrences+=1
                duplicates+=int(row["deduplicated"] is True)
            with closing(store.connect()) as c:
                c.execute("PRAGMA query_only=ON")
                count=c.execute("SELECT COUNT(*) FROM events WHERE status!='superseded'").fetchone()[0]
                effects=c.execute("SELECT COUNT(*) FROM calendar_events_audit WHERE event_type='EVENT_RECORDED'").fetchone()[0]
            retained=sum(p.stat().st_size for p in (path,Path(str(path)+"-wal"),Path(str(path)+"-shm")) if p.is_file())
            snapshots.append({"pass":n+1,"occurrences":occurrences,"duplicate_occurrences":duplicates,
                              "unique_committed_events":count,"recorded_effects":effects,
                              "retained_database_bytes":retained})
        expected=unique
        stable=all(r["unique_committed_events"]==r["recorded_effects"]==expected for r in snapshots)
        stable=stable and duplicates==unique*(passes-1)
        audit=store.audit_integrity()
        return {"schema":SCHEMA,**labeled_local_evidence("calendar_event_volume"),
                "status":"passed" if stable and audit["status"]=="consistent_receipts" else "held",
                "unique_fixture_inputs":unique,"passes":passes,"occurrences":occurrences,
                "duplicate_occurrences":duplicates,"duplicate_ratio":duplicates/occurrences,
                "occurrences_per_unique_effect":occurrences/snapshots[-1]["recorded_effects"] if snapshots[-1]["recorded_effects"] else None,
                "stable_committed_effects":stable,"snapshots":snapshots,
                "audit_consistency":audit["status"],"external_calendar_action_performed":False,
                "live_host_verified":False}

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unique",type=int,default=50)
    parser.add_argument("--passes",type=int,default=3)
    args=parser.parse_args(argv)
    try:
        report=measure(args.unique,args.passes)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="passed" else 2

if __name__=="__main__":
    raise SystemExit(main())
