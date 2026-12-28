"""PR37-015: bounded clock evidence; wall timestamps never establish causality."""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import math

SCHEMA = "MSC-CLOCK-INTEGRITY-1.0"
SKEW_LIMIT_SECONDS = 5.0


def _utc(value):
    if type(value) is not datetime or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("invalid_aware_clock")
    return value.astimezone(timezone.utc)


def utc_timestamp(value):
    if type(value) is not str or not 1 <= len(value) <= 128:
        raise ValueError("invalid_timestamp")
    try:
        stamp = datetime.fromisoformat(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError("invalid_timestamp") from None
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("naive_timestamp")
    try:
        return _utc(stamp)
    except (ValueError, TypeError, OverflowError):
        raise ValueError("invalid_aware_timestamp") from None


def _clock_sample(before_wall, after_wall, elapsed):
    if type(elapsed) not in (int, float):
        raise ValueError("invalid_elapsed_time")
    try:
        if not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError("invalid_elapsed_time")
        before, after = _utc(before_wall), _utc(after_wall)
        # Compare UTC instants rather than subtracting local datetimes with
        # identical tzinfo objects across offset changes.
        delta = (after - before).total_seconds()
        if not math.isfinite(delta) or delta < 0 or abs(delta - elapsed) > SKEW_LIMIT_SECONDS:
            raise ValueError("clock_discontinuity")
    except (ValueError, TypeError, OverflowError):
        raise ValueError("clock_discontinuity") from None
    return before, after


def clock_discontinuity(before_wall, after_wall, elapsed):
    try:
        _clock_sample(before_wall, after_wall, elapsed)
    except ValueError:
        return True
    return False


def peer_clock_report(date_header, start_wall, end_wall, elapsed):
    result = {"schema": SCHEMA, "status": "unknown", "offset_seconds": None,
              "uncertainty_seconds": None, "source": "http_date",
              "peer_identity_verified": False, "causal_order_verified": False}
    try:
        start_wall, end_wall = _clock_sample(start_wall, end_wall, elapsed)
    except ValueError:
        return {**result, "status": "local_clock_discontinuity"}
    if type(date_header) is not str or not 1 <= len(date_header) <= 128 or not date_header.isascii():
        return result
    try:
        peer = _utc(parsedate_to_datetime(date_header))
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
