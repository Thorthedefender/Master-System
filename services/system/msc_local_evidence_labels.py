"""Typed local evidence labels, not a live-host admission mechanism.

The three implemented evidence sources have fixed provenance classes.
None can verify a deployed host or mint its acceptance receipt.
"""
from dataclasses import dataclass
from types import MappingProxyType

SCHEMA = "MSC-LOCAL-EVIDENCE-LABEL-1.0"

@dataclass(frozen=True, slots=True)
class _Source:
    evidence_class: str
    environment_class: str
    workload: str
    workload_revision: int

_SOURCES = MappingProxyType({
    "synthetic_capacity_envelope": _Source("synthetic_fixture","disposable_local_fixture","fixed_calendar_capacity_envelope",1),
    "startup_timing_fixture": _Source("synthetic_fixture","disposable_local_fixture","fresh_and_existing_master_boot",1),
    "fixture_restore_drill": _Source("synthetic_fixture","disposable_local_fixture","persistent_fixture_restore",1),
    "migration_restart_fixture": _Source("synthetic_fixture","disposable_local_fixture","historical_migration_interrupt_reopen",1),
    "historical_migration_fixture": _Source("synthetic_fixture","disposable_local_fixture","historical_master_schema_migration",1),
    "migration_disk_threshold_fixture": _Source("synthetic_fixture","disposable_local_fixture","migration_disk_threshold",1),
    "calendar_event_volume": _Source("synthetic_fixture","disposable_local_fixture","calendar_event_volume",1),
    "calendar_leak_probe": _Source("synthetic_fixture","disposable_local_fixture","calendar_resource_retention",1),
    "synthetic_performance_baseline": _Source("synthetic_fixture","disposable_local_fixture","versioned_calendar_performance_baseline",1),
    "calendar_allocation_profile": _Source("synthetic_fixture","disposable_local_fixture","calendar_timeline_allocation",1),
    "calendar_profile": _Source("synthetic_fixture","disposable_local_fixture","calendar_timeline_query",1),
    "backup_review": _Source("supplied_snapshot","local_offline_review","backup_archive_review",1),
    "archive_staging_profile": _Source("synthetic_fixture","disposable_local_fixture","archive_streaming_staging_profile",1),
    "sqlite_health": _Source("unattested_local_observation","local_database_inspection","sqlite_health",1),
})

def evidence_label(source: str) -> dict:
    if type(source) is not str or source not in _SOURCES:
        raise ValueError("unknown_local_evidence_source")
    spec=_SOURCES[source]
    return {"schema":SCHEMA,"source":source,"evidence_class":spec.evidence_class,
            "environment_class":spec.environment_class,"workload":spec.workload,
            "workload_revision":spec.workload_revision,
            "acceptance_status":"local_evidence_only","live_host_verified":False}

def host_evidence_gate(label) -> dict:
    """Hold host acceptance: local sources cannot attest actual deployment."""
    try:
        expected=evidence_label(label.get("source")) if type(label) is dict else None
        valid=(expected is not None and label.keys()==expected.keys()
               and all(type(label[key]) is type(value) and label[key]==value
                       for key,value in expected.items()))
    except ValueError:
        valid=False
    return {"status":"held","live_host_verified":False,"host_acceptance_verified":False,
            "reason":"separate_live_host_review_required" if valid else "unrecognized_or_invalid_evidence"}

def labeled_local_evidence(source: str) -> dict:
    label=evidence_label(source)
    return {"evidence":label,"host_acceptance":host_evidence_gate(label)}
