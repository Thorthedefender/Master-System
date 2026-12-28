"""Bounded read-only Calendar candidate review-queue baseline.

Counts persisted arrivals and terminal review decisions, not delivered events
or automated execution. Unknown/inconsistent scope is held rather than zero.
"""
from __future__ import annotations

from datetime import datetime, timezone
import sqlite3

SCHEMA = "MSC-CALENDAR-QUEUE-BASELINE-1.0"
MAX_ROWS = 1000
WINDOW_SECONDS = 3600
STATES = ("pending", "approved", "rejected", "outdated")


def _stamp(value):
    if type(value) is not str or len(value) > 128:
        raise ValueError("invalid_queue_timestamp")
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("invalid_queue_timestamp")
    return stamp.astimezone(timezone.utc)


def queue_baseline(c, person_id=None, *, observed_at):
    """Use caller's already selected read snapshot; emit no IDs or content."""
    result = {"schema": SCHEMA, "source": "calendar_candidate_queue",
              "scope": "selected_person" if person_id else "existing_all_candidate_scope",
              "window_seconds": WINDOW_SECONDS, "row_budget": MAX_ROWS,
              "state_counts": None, "arrivals": None, "review_completions": None,
              "pending_review": None, "oldest_pending_seconds": None, "pending_age_buckets": None,
              "throughput_per_hour": None, "observed_at": None, "status": "held",
              "source_coverage": "calendar_candidates_only",
              "ingest_candidate_queue_status": "not_measured",
              "external_delivery_measured": False, "live_host_verified": False}
    try:
        observed = _stamp(observed_at)
        result["observed_at"] = observed.isoformat()
        where = " WHERE person_id=?" if person_id else ""
        args = (person_id,) if person_id else ()
        candidates = list(c.execute("SELECT candidate_id,status,created_at,updated_at FROM calendar_candidates"
                                      + where + " LIMIT ?", (*args, MAX_ROWS+1)))
        if len(candidates) > MAX_ROWS:
            return {**result, "reason": "candidate_scope_over_budget"}
        review_where = " WHERE c.person_id=?" if person_id else ""
        reviews = list(c.execute("SELECT r.candidate_id,r.action,r.created_at FROM calendar_candidate_reviews r "
                    "JOIN calendar_candidates c ON c.candidate_id=r.candidate_id"
                    + review_where + " LIMIT ?", (*args, MAX_ROWS+1)))
        if len(reviews) > MAX_ROWS:
            return {**result, "reason": "review_scope_over_budget"}
        review_map = {}
        for key, action, reviewed in reviews:
            if key in review_map or action not in STATES[1:]:
                raise ValueError("invalid_review_evidence")
            review_map[key] = (action, _stamp(reviewed))
        states = dict.fromkeys(STATES, 0)
        arrivals = completions = 0
        ages = []
        for key,status,created,updated in candidates:
            if status not in STATES:
                raise ValueError("invalid_candidate_state")
            created,updated = _stamp(created),_stamp(updated)
            if not created <= updated <= observed:
                raise ValueError("inconsistent_candidate_time")
            states[status] += 1
            if (observed-created).total_seconds() <= WINDOW_SECONDS:
                arrivals += 1
            review = review_map.pop(key, None)
            if status == "pending":
                if review is not None:
                    raise ValueError("inconsistent_pending_review")
                ages.append((observed-created).total_seconds())
            else:
                if review != (status, updated):
                    raise ValueError("terminal_review_unverified")
                if (observed-updated).total_seconds() <= WINDOW_SECONDS:
                    completions += 1
        if review_map:
            raise ValueError("unmatched_review")
    except (TypeError, ValueError, OverflowError, sqlite3.Error):
        return {**result,"reason":"queue_observation_unverified"}
    return {**result,"status":"observed","state_counts":states,
            "arrivals":arrivals,"review_completions":completions,"pending_review":states["pending"],
            "oldest_pending_seconds":max(ages) if ages else None,
            "pending_age_buckets":{"under_one_hour":sum(a<3600 for a in ages),
               "one_to_24_hours":sum(3600<=a<86400 for a in ages),
               "at_least_24_hours":sum(a>=86400 for a in ages)},
            "throughput_per_hour":completions}
