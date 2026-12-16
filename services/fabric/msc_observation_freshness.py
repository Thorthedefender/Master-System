"""PR37-012: bounded, monotonic receipt freshness, not source attestation."""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import json
import threading
import time

from services.system.msc_clock_integrity import utc_timestamp, clock_discontinuity

SCHEMA = "MSC-WORLD-FRESHNESS-1.0"
MAX_RECEIPTS = 2048
TTL = {"service": 60, "probe": 60, "relationship": 120, "default": 300}


def _digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":"),
                                    default=str).encode()).hexdigest()


class ObservationFreshness:
    def __init__(self, *, monotonic=time.monotonic, wall=None):
        self.monotonic = monotonic
        self.wall = wall or (lambda: datetime.now(timezone.utc))
        self.lock = threading.Lock()
        self.receipts = OrderedDict()

    def record(self, key, row, *, complete=True):
        with self.lock:
            self.receipts[key] = (_digest(row), self.monotonic(), complete, self.wall())
            self.receipts.move_to_end(key)
            while len(self.receipts) > MAX_RECEIPTS:
                self.receipts.popitem(last=False)

    def classify(self, key, row, kind):
        ttl = TTL.get(kind, TTL["default"])
        def result(status, age=None):
            return {"schema": SCHEMA, "status": status, "age_seconds": age,
                    "ttl_seconds": ttl, "current_evidence_eligible": status == "recent_local_receipt",
                    "refresh_required": status != "recent_local_receipt",
                    "source_time_verified": False}
        try:
            observed = utc_timestamp(row["updated_at"])
            if observed > self.wall():
                return result("future_timestamp")
        except (ValueError, TypeError, KeyError, OverflowError):
            return result("invalid_timestamp")
        with self.lock:
            receipt = self.receipts.get(key)
            if receipt is None or receipt[0] != _digest(row):
                return result("historical_or_untracked")
            age = self.monotonic() - receipt[1]
            if age < 0:
                return result("clock_discontinuity")
            if age >= ttl:
                return result("expired", round(age, 3))
            if clock_discontinuity(receipt[3], self.wall(), age):
                return result("clock_discontinuity", round(age, 3))
            if not receipt[2]:
                return result("partial_update", round(age, 3))
            return result("recent_local_receipt", round(age, 3))
