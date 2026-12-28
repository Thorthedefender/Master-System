"""Versioned manual synthetic performance baseline across fixed workloads.

No supplied database, arbitrary command, external service, deployed host
measurement or automated action. Source byte pins describe this installed
fixture implementation, not an independently attested deployment revision.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
from time import perf_counter_ns

from services.calendar.msc_calendar_event_volume import measure as event_volume
from services.calendar.msc_calendar_profile import profile as timeline_profile
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA = "MSC-SYNTHETIC-PERFORMANCE-BASELINE-1.0"
WORKLOADS = ("calendar_event_volume", "calendar_timeline")
SOURCES = ("services/system/msc_synthetic_baseline.py",
           "services/system/msc_local_evidence_labels.py",
           "services/calendar/msc_calendar_store.py",
           "services/calendar/msc_calendar_event_volume.py",
           "services/calendar/msc_calendar_profile.py",
           "services/calendar/msc_calendar_queue_baseline.py",
           "services/storage/msc_sqlite.py",
           "services/storage/msc_ingest_candidates.py")


def _resources():
    """Local process view; explicitly distinguish unknown/unlimited capacity."""
    logical = os.cpu_count()
    try:
        affinity = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        affinity = None
    try:
        import resource
        limit, _ = resource.getrlimit(resource.RLIMIT_AS)
        address_space_limit = limit if limit != resource.RLIM_INFINITY else None
        address_space_status = "finite" if address_space_limit is not None else "unlimited_process_rlimit"
    except (ImportError, AttributeError, OSError, ValueError):
        address_space_limit = None
        address_space_status = "unavailable"
    return {"scope":"unattested_local_process_view","host_visible_logical_cpu_count":logical,
            "process_cpu_affinity_count":affinity,"process_address_space_limit_bytes":address_space_limit,
            "address_space_limit_status":address_space_status,
            "container_memory_budget_verified":False,"deployed_host_resources_verified":False}


def _manifest(workload, repeats):
    if type(workload) is not str or workload not in WORKLOADS:
        raise ValueError("unknown_synthetic_workload")
    if type(repeats) is not int or not 2<=repeats<=3:
        raise ValueError("invalid_fixture_repeat_count")
    root=Path(__file__).resolve().parents[2]
    settings=({"unique":50,"passes":3} if workload=="calendar_event_volume"
              else {"events":2400,"limit":200})
    return {"schema":SCHEMA,"recipe_revision":1,"workload":workload,"parameters":settings,
            "repeat_count":repeats,"seed":"fixed_disposable_calendar_recipe_v1",
            "source_sha256":{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in SOURCES},
            "environment":{"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
                           "system":platform.system(),"machine":platform.machine()},
            "resources":_resources(),"deployed_revision_verified":False}


def _project(workload):
    if workload=="calendar_event_volume":
        report=event_volume(50,3)
        last=report["snapshots"][-1]
        return (report["status"]=="passed",{"occurrences":report["occurrences"],
                 "duplicates":report["duplicate_occurrences"],"unique_events":last["unique_committed_events"],
                 "recorded_effects":last["recorded_effects"],"audit_consistency":report["audit_consistency"]})
    report=timeline_profile(2400,200)
    base,candidate=report["baseline"],report["candidate"]
    return (report["result_parity"] and report["candidate_index_observed"],
            {"rows":candidate["rows_returned"],"ordered_id_sha256":candidate["ordered_id_sha256"],
             "baseline_vm_steps":base["native_vm_steps"],"candidate_vm_steps":candidate["native_vm_steps"],
             "native_select_count":candidate["native_select_count"]})


def measure(workload, repeats=3):
    manifest=_manifest(workload,repeats)
    digest=hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
    runs=[]
    for number in range(1,repeats+1):
        begin=perf_counter_ns()
        success,metrics=_project(workload)
        runs.append({"sample":number,"elapsed_ns":perf_counter_ns()-begin,"fixture_result_valid":success,"metrics":metrics})
    stable=all(row["fixture_result_valid"] and row["metrics"]==runs[0]["metrics"] for row in runs)
    durations=[row["elapsed_ns"] for row in runs]
    return {"schema":SCHEMA,**labeled_local_evidence("synthetic_performance_baseline"),
            "status":"comparable" if stable else "held","manifest":manifest,"manifest_sha256":digest,
            "runs":runs,"stable_fixture_metrics":stable,
            "elapsed_ns_min":min(durations),"elapsed_ns_max":max(durations),
            "elapsed_ns_range":max(durations)-min(durations),
            "elapsed_ns_mean":sum(durations)/len(durations),
            "elapsed_ns_total":sum(durations),"instrumented_local_timing_only":True,
            "live_host_verified":False,"host_acceptance_verified":False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workload",required=True,choices=WORKLOADS)
    parser.add_argument("--repeat",type=int,default=3)
    args=parser.parse_args(argv)
    try:
        report=measure(args.workload,args.repeat)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="comparable" else 2


if __name__=="__main__":
    raise SystemExit(main())
