"""PR37-015: bounded clock evidence; wall timestamps never establish causality."""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import math

SCHEMA = "MSC-CLOCK-INTEGRITY-1.0"
SKEW_LIMIT_SECONDS = 5.0


def utc_timestamp(value):
    if type(value) is not str:
        raise ValueError("invalid_timestamp")
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("naive_timestamp")
    return stamp.astimezone(timezone.utc)


def clock_discontinuity(before_wall, after_wall, elapsed):
    if not math.isfinite(elapsed) or elapsed < 0:
        return True
    delta = (after_wall - before_wall).total_seconds()
    return not math.isfinite(delta) or delta < 0 or abs(delta - elapsed) > SKEW_LIMIT_SECONDS


def peer_clock_report(date_header, start_wall, end_wall, elapsed):
    result = {"schema": SCHEMA, "status": "unknown", "offset_seconds": None,
              "uncertainty_seconds": None, "source": "http_date",
              "peer_identity_verified": False, "causal_order_verified": False}
    if clock_discontinuity(start_wall, end_wall, elapsed):
        return {**result, "status": "local_clock_discontinuity"}
    try:
        peer = parsedate_to_datetime(date_header)
        if peer.tzinfo is None or peer.utcoffset() is None:
            return result
        peer = peer.astimezone(timezone.utc)
        midpoint = start_wall + (end_wall - start_wall) / 2
        offset = (peer - midpoint).total_seconds()
        uncertainty = elapsed / 2 + 1.0
    except (ValueError, TypeError, OverflowError, IndexError, AttributeError):
        return result
    status = ("skew_suspected" if abs(offset) - uncertainty > SKEW_LIMIT_SECONDS
              else "within_observed_tolerance" if abs(offset) + uncertainty <= SKEW_LIMIT_SECONDS
              else "indeterminate")
    return {**result, "status": status, "offset_seconds": round(offset, 3),
            "uncertainty_seconds": round(uncertainty, 3)}
