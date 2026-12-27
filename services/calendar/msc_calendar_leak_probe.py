"""Manually measure resource retention across a bounded disposable calendar workload.

Linux current-process observations only; no supplied database, external service,
host process inspection, scheduler or assertion that the process is leak-free.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from time import perf_counter_ns

from services.calendar.msc_calendar_store import CalendarStore
from services.calendar.msc_calendar_profile import _seed
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA = "MSC-CALENDAR-LEAK-PROBE-1.0"
WARMUP = 100
SAMPLE_INTERVAL = 100
FIXTURE_EVENTS = 240
LIMIT = 30


def _sample():
    """Sample only this process, never enumerate other processes or emit handles."""
    try:
        fields = {}
        for line in Path("/proc/self/status").read_text().splitlines():
            key, sep, value = line.partition(":")
            if sep and key in ("VmRSS", "Threads"):
                fields[key] = value.split()
        rss, threads = fields["VmRSS"], fields["Threads"]
        if len(rss) != 2 or rss[1] != "kB" or len(threads) != 1:
            raise ValueError("invalid_process_sample")
        values = {"rss_bytes": int(rss[0]) * 1024, "threads": int(threads[0]),
                  "open_handles": len(list(Path("/proc/self/fd").iterdir()))}
        if any(type(v) is not int or v <= 0 for v in values.values()):
            raise ValueError("invalid_process_sample")
        return values
    except (OSError, KeyError, ValueError):
        return None


def _slope(samples):
    x = [s["cycle"] for s in samples]
    y = [s["rss_bytes"] for s in samples]
    xm, ym = sum(x) / len(x), sum(y) / len(y)
    denominator = sum((n - xm) ** 2 for n in x)
    return sum((a - xm) * (b - ym) for a, b in zip(x, y)) / denominator


def measure(cycles=2000):
    if type(cycles) is not int or not 300 <= cycles <= 6000 or cycles % SAMPLE_INTERVAL:
        raise ValueError("invalid_fixture_cycle_count")
    start = perf_counter_ns()
    before = _sample()
    samples = []
    stable = True
    resource_samples_available = before is not None
    digest = None
    expected_failures = observed_failures = 0
    with tempfile.TemporaryDirectory(prefix="msc-calendar-leak-probe-") as temp:
        store = CalendarStore(Path(temp) / "synthetic.sqlite3")
        _seed(store, FIXTURE_EVENTS)
        for cycle in range(1, WARMUP + cycles + 1):
            # Ordinary native read, then a no-match read. Neither mutates rows.
            rows = store.timeline(person_id="fixture-owner", limit=LIMIT)
            projection = hashlib.sha256(json.dumps(rows, sort_keys=True,
                         separators=(",", ":")).encode()).hexdigest()
            if digest is None:
                digest = projection
            stable &= (projection == digest and len(rows) == LIMIT and
                       store.timeline(person_id="absent-fixture", limit=LIMIT) == [])
            del rows
            if cycle % 10 == 0:
                expected_failures += 1
                try:
                    store.timeline(person_id="fixture-owner", limit="invalid-fixture-limit")
                except ValueError:
                    observed_failures += 1
            if cycle >= WARMUP and (cycle - WARMUP) % SAMPLE_INTERVAL == 0:
                sample = _sample()
                resource_samples_available &= sample is not None
                samples.append({"cycle": cycle - WARMUP,
                    **(sample or {"rss_bytes": None, "threads": None, "open_handles": None}),
                    "managed_connections": store.connection_diagnostics()["active"]})
        # The final count is checked independently from sampling.
        final_connections = store.connection_diagnostics()["active"]
    after = _sample()
    resource_samples_available &= after is not None
    resource_samples_available &= all(s["rss_bytes"] is not None for s in samples)
    connections_released = final_connections == 0 and all(s["managed_connections"] == 0 for s in samples)
    handles_released = (resource_samples_available and
                        after["open_handles"] == before["open_handles"] and
                        all(s["open_handles"] == samples[0]["open_handles"] for s in samples))
    threads_released = (resource_samples_available and
                        after["threads"] == before["threads"] and
                        all(s["threads"] == samples[0]["threads"] for s in samples))
    recovery_ok = expected_failures == observed_failures
    adequate = recovery_ok and resource_samples_available and connections_released and handles_released and threads_released and stable
    return {"schema": SCHEMA, **labeled_local_evidence("calendar_leak_probe"),
        "status": "measured" if adequate else "held",
        "fixture_events": FIXTURE_EVENTS, "timeline_limit": LIMIT, "warmup_cycles": WARMUP,
        "measured_cycles": cycles, "sample_interval_cycles": SAMPLE_INTERVAL,
        "elapsed_ns": perf_counter_ns() - start, "samples": samples, "before": before, "after": after,
        "stable_result_digest": digest, "stable_read_results": bool(stable),
        "expected_failed_reads": expected_failures, "observed_failed_reads": observed_failures,
        "resource_samples_available": bool(resource_samples_available),
        "managed_connections_released": connections_released,
        "handles_released": bool(handles_released), "threads_released": bool(threads_released),
        "steady_state_rss_slope_bytes_per_cycle": _slope(samples) if resource_samples_available else None,
        "steady_state_rss_range_bytes": (max(s["rss_bytes"] for s in samples) -
            min(s["rss_bytes"] for s in samples)) if resource_samples_available else None,
        "zero_leak_claim": False, "live_host_verified": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, default=2000)
    args = parser.parse_args(argv)
    try:
        report = measure(args.cycles)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "measured" else 2


if __name__ == "__main__":
    raise SystemExit(main())
