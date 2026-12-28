"""PR37-012: bounded, monotonic receipt freshness, not source attestation."""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import json
import math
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

    def _clock_sample(self):
        try:
            mono=self.monotonic()
            wall=self.wall()
            if (type(mono) not in (int,float) or not 0<=mono<=1e308
                    or not isinstance(wall,datetime) or wall.tzinfo is None
                    or wall.utcoffset() is None):
                return None
            return mono,wall
        except (TypeError,ValueError,OverflowError,RuntimeError):
            return None

    def record(self, key, row, *, complete=True):
        with self.lock:
            sample=self._clock_sample()
            if sample is None:
                # A new unmeasured observation cannot reuse an older receipt.
                self.receipts.pop(key,None)
                return
            mono,wall=sample
            self.receipts[key] = (_digest(row), mono, complete is True, wall)
            self.receipts.move_to_end(key)
            while len(self.receipts) > MAX_RECEIPTS:
                self.receipts.popitem(last=False)

    def classify(self, key, row, kind):
        ttl = TTL.get(kind, TTL["default"]) if type(kind) is str else TTL["default"]
        def result(status, age=None):
            return {"schema": SCHEMA, "status": status, "age_seconds": age,
                    "ttl_seconds": ttl, "current_evidence_eligible": status == "recent_local_receipt",
                    "refresh_required": status != "recent_local_receipt",
                    "source_time_verified": False}
        sample=self._clock_sample()
        if sample is None:
            return result("clock_discontinuity")
        mono,wall=sample
        try:
            observed = utc_timestamp(row["updated_at"])
            if observed > wall:
                return result("future_timestamp")
        except (ValueError, TypeError, KeyError, OverflowError):
            return result("invalid_timestamp")
        with self.lock:
            receipt = self.receipts.get(key)
            if receipt is None or receipt[0] != _digest(row):
                return result("historical_or_untracked")
            age = mono - receipt[1]
            if not math.isfinite(age) or age < 0:
                return result("clock_discontinuity")
            if age >= ttl:
                return result("expired", round(age, 3))
            try:
                discontinuous=clock_discontinuity(receipt[3], wall, age)
            except (TypeError,ValueError,OverflowError):
                discontinuous=True
            if discontinuous:
                return result("clock_discontinuity", round(age, 3))
            if not receipt[2]:
                return result("partial_update", round(age, 3))
            return result("recent_local_receipt", round(age, 3))
