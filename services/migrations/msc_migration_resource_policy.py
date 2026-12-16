"""Opt-in migration read-worker policy. No autonomous job or GPU dispatch."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
import json
import re

from services.migrations.msc_migration_read_workers import read_worker_count

_TIME = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
_KEYS = {"timezone", "start", "end", "normal_workers", "high_workers",
         "normal_ram_reserve_bytes", "high_ram_reserve_bytes", "batch_size"}


def _positive(value, *, zero=False):
    if type(value) is not int or value < (0 if zero else 1):
        raise ValueError("invalid migration resource budget")
    return value


def parse_resource_policy(raw):
    """Strict owner deployment configuration; no implicit high-power defaults."""
    if not raw:
        return None
    policy = json.loads(raw)
    if not isinstance(policy, dict) or set(policy) != _KEYS:
        raise ValueError("migration resource policy requires exact configuration fields")
    if not isinstance(policy["timezone"], str):
        raise ValueError("explicit IANA timezone required")
    ZoneInfo(policy["timezone"])
    for field in ("start", "end"):
        if not isinstance(policy[field], str) or not _TIME.fullmatch(policy[field]):
            raise ValueError("execution window requires HH:MM")
    if policy["start"] == policy["end"]:
        raise ValueError("ambiguous full-day execution window")
    for field in ("normal_workers", "high_workers", "batch_size"):
        _positive(policy[field])
    for field in ("normal_ram_reserve_bytes", "high_ram_reserve_bytes"):
        _positive(policy[field], zero=True)
    if policy["high_workers"] < policy["normal_workers"]:
        raise ValueError("high-power worker cap below normal cap")
    if policy["batch_size"] > 256:
        raise ValueError("migration batch size exceeds 256")
    return policy


def resource_decision(policy, *, clock, items, bytes_per_worker, cpu_limit,
                      memory_available):
    """Compute limits at a batch boundary, not a reservation of host resources."""
    if not isinstance(clock, datetime) or clock.utcoffset() is None:
        raise ValueError("offset-aware resource clock required")
    local = clock.astimezone(ZoneInfo(policy["timezone"]))
    current = local.strftime("%H:%M")
    start, end = policy["start"], policy["end"]
    active = start <= current < end if start < end else current >= start or current < end
    prefix = "high" if active else "normal"
    cap = policy[prefix + "_workers"]
    reserve = policy[prefix + "_ram_reserve_bytes"]
    available = None if memory_available is None else max(0, memory_available - reserve)
    # When a configured reserve cannot be established, do not launch work.
    admitted = available is not None and available >= bytes_per_worker
    workers = read_worker_count(str(cap), items=items, bytes_per_worker=bytes_per_worker,
                                cpu_limit=cpu_limit, memory_available=available) if admitted else 0
    return {"mode": "HIGH_POWER" if active else "NORMAL",
            "local_clock": local.isoformat(), "workers": workers,
            "cpu_limit": cpu_limit, "memory_available_bytes": memory_available,
            "ram_reserve_bytes": reserve, "estimated_bytes_per_worker": bytes_per_worker,
            "gpu_execution_enabled": False,
            "host_resources_reserved": False,
            "scheduled_job_started": False}


def scheduled_read_map(function, items, *, policy, clock, cpu_probe, memory_probe, mapper,
                       bytes_per_worker):
    """Re-evaluate schedule and headroom before each finite batch.

    A running batch is allowed to finish. No sleep, auto retry, background
    scheduling, partial success receipt, or GPU execution.
    """
    output, decisions = [], []
    for offset in range(0, len(items), policy["batch_size"]):
        batch = items[offset:offset + policy["batch_size"]]
        decision = resource_decision(policy, clock=clock(), items=len(batch),
                                     bytes_per_worker=bytes_per_worker,
                                     cpu_limit=cpu_probe(), memory_available=memory_probe())
        if not decision["workers"]:
            raise ValueError("migration read batch blocked: insufficient or unknown RAM headroom")
        decisions.append(decision)
        output.extend(mapper(function, batch, workers=decision["workers"]))
    return output, decisions
