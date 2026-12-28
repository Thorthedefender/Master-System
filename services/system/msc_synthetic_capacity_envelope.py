"""Fixed manual CalendarStore capacity observations, never a host sizing promise."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
from time import perf_counter_ns
import tracemalloc

from services.calendar.msc_calendar_event_volume import measure as volume
from services.calendar.msc_calendar_profile import profile as timeline
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA="MSC-SYNTHETIC-CAPACITY-ENVELOPE-1.0"
VOLUME_POINTS=(20,50,100)
TIMELINE_POINTS=((600,50),(1200,100),(2400,200))
REPEATS=2
SOURCES=("services/system/msc_synthetic_capacity_envelope.py",
         "services/system/msc_local_evidence_labels.py",
         "services/calendar/msc_calendar_event_volume.py",
         "services/calendar/msc_calendar_profile.py",
         "services/calendar/msc_calendar_store.py","services/storage/msc_sqlite.py")


def _volume(point):
    result=volume(point,3)
    last=result["snapshots"][-1]
    projection={"occurrences":result["occurrences"],"duplicate_occurrences":result["duplicate_occurrences"],
                "unique_committed_events":last["unique_committed_events"],
                "recorded_effects":last["recorded_effects"],"audit_consistency":result["audit_consistency"]}
    valid=(result["status"]=="passed" and projection["occurrences"]==3*point
           and projection["duplicate_occurrences"]==2*point
           and projection["unique_committed_events"]==projection["recorded_effects"]==point)
    return valid,projection,{"fixture_retained_database_bytes":last["retained_database_bytes"]}


def _timeline(point):
    events,limit=point
    result=timeline(events,limit);current=result["candidate"]
    projection={"rows":current["rows_returned"],"ordered_id_sha256":current["ordered_id_sha256"],
                "native_select_count":current["native_select_count"],"native_vm_steps":current["native_vm_steps"]}
    valid=(result["result_parity"] and result["candidate_index_observed"] and projection["rows"]==limit)
    return valid,projection,{"query_elapsed_ns":current["instrumented_elapsed_ns"]}


def _sample(fn,point):
    if tracemalloc.is_tracing():
        raise RuntimeError("preexisting_allocation_tracer")
    tracemalloc.start()
    start=perf_counter_ns()
    try:
        valid,metrics,observed=fn(point)
        elapsed=perf_counter_ns()-start
        _,peak=tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return {"valid":valid,"stable_metrics":metrics,"observed":observed,
            "fixture_elapsed_ns":elapsed,"traced_python_peak_bytes":peak}


def _interval(values):
    return {"minimum":min(values),"maximum":max(values)}


def _source_manifest():
    root=Path(__file__).resolve().parents[2]
    return {"source_sha256":{path:hashlib.sha256((root/path).read_bytes()).hexdigest() for path in SOURCES},
            "python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
            "recipe_revision":1,"volume_points":VOLUME_POINTS,"timeline_points":TIMELINE_POINTS,
            "repeats":REPEATS}


def measure():
    result={"schema":SCHEMA,**labeled_local_evidence("synthetic_capacity_envelope"),
            "manifest":None,"points":[],"deployed_capacity_verified":False,
            "supported_host_limit":None,"maximum_capacity_measured":False,
            "measurement_scope":"fixed_discrete_synthetic_points_with_instrumentation",
            "process_native_heap_measured":False}
    try:
        result["manifest"]=_source_manifest()
        for name,fn,points in (("event_volume",_volume,VOLUME_POINTS),("timeline",_timeline,TIMELINE_POINTS)):
            for point in points:
                samples=[_sample(fn,point) for _ in range(REPEATS)]
                stable=all(s["valid"] is True and s["stable_metrics"]==samples[0]["stable_metrics"]
                           and type(s["fixture_elapsed_ns"]) is int and s["fixture_elapsed_ns"]>0 for s in samples)
                case={"workload":name,"parameters":point,"repeat_count":REPEATS,"stable":stable,
                      "samples":samples,"elapsed_ns_range":_interval([s["fixture_elapsed_ns"] for s in samples]),
                      "traced_python_peak_bytes_range":_interval([s["traced_python_peak_bytes"] for s in samples])}
                if stable:
                    metrics=samples[0]["stable_metrics"]
                    units=metrics["occurrences"] if name=="event_volume" else metrics["rows"]
                    case["instrumented_whole_fixture_units_per_second_range"]=_interval(
                        [round(units*1e9/s["fixture_elapsed_ns"],3) for s in samples])
                    if name=="timeline":
                        case["observed_bottleneck"]={"native_select_count":metrics["native_select_count"],
                            "rows":metrics["rows"],"selects_per_row":metrics["native_select_count"]/metrics["rows"]}
                result["points"].append(case)
                if not stable:
                    return {**result,"status":"held","reason":"fixture_metrics_not_repeatable"}
    except (RuntimeError,OSError,ValueError,sqlite3.Error):
        return {**result,"status":"held","reason":"fixture_measurement_unavailable"}
    return {**result,"status":"passed",
            "interpretation":"Only these discrete tested workloads and fixture conditions; no extrapolation or SLA."}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.parse_args(argv)
    report=measure()
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="passed" else 2


if __name__=="__main__":
    raise SystemExit(main())
