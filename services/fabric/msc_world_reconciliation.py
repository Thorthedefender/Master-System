"""PR37-020: bounded keyset reconciliation of native subscription metadata.

The cursor bounds a sweep, not a global immutable snapshot. Repair is explicit
and only reconstructs missing derived receipts behind a committed checkpoint.
No authoritative observations, native events or external effects are repaired.
"""
from contextlib import closing
import sqlite3

from services.fabric.msc_world_subscription import integer, position, MAX_PAGE, SubscriptionIntegrityError

SCHEMA = "MSC-WORLD-RECONCILIATION-1.0"
LANES = ("feed", "receipts")


def preview(con, *, lane="feed", after=0, upper=None, limit=50):
    if lane not in LANES:
        raise ValueError("invalid_reconciliation_lane")
    integer(after)
    integer(limit, minimum=1, maximum=MAX_PAGE)
    cursor, head = position(con)
    receipt_head = con.execute("SELECT COALESCE(MAX(sequence),0) FROM world_subscription_receipt").fetchone()[0]
    current_upper = max(head, receipt_head)
    if upper is None:
        if after:
            raise ValueError("upper_required_for_continuation")
        upper = current_upper
    integer(upper)
    if after > upper or upper > current_upper:
        raise ValueError("invalid_reconciliation_window")
    if lane == "feed":
        rows = con.execute("""SELECT f.sequence,f.event_id,f.event_type,
            e.event_id,e.event_type,r.event_id
            FROM world_subscription_feed f
            LEFT JOIN world_events e ON e.event_id=f.event_id
            LEFT JOIN world_subscription_receipt r ON r.sequence=f.sequence
            WHERE f.sequence>? AND f.sequence<=? ORDER BY f.sequence LIMIT ?""",
            (after, upper, limit+1)).fetchall()
    else:
        rows = con.execute("""SELECT r.sequence,r.event_id,f.event_id
            FROM world_subscription_receipt r
            LEFT JOIN world_subscription_feed f ON f.sequence=r.sequence
            WHERE r.sequence>? AND r.sequence<=? ORDER BY r.sequence LIMIT ?""",
            (after, upper, limit+1)).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    issues = []
    previous = after
    for row in rows:
        seq = row[0]
        if lane == "feed":
            _, event_id, event_type, source_id, source_type, receipt_id = row
            if seq > previous + 1:
                issues.append({"kind": "feed_sequence_gap", "first": previous+1, "last": seq-1,
                               "repairable": False})
            if source_id is None or source_type != event_type:
                issues.append({"kind": "missing_or_mismatched_native_event", "sequence": seq,
                               "repairable": False})
            if seq <= cursor and receipt_id is None:
                issues.append({"kind": "missing_receipt", "sequence": seq, "event_id": event_id,
                               "repairable": source_id is not None and source_type == event_type})
            elif receipt_id is not None and (seq > cursor or receipt_id != event_id):
                issues.append({"kind": "unexpected_receipt", "sequence": seq, "repairable": False})
        else:
            _, receipt_id, feed_id = row
            if feed_id is None or receipt_id != feed_id or seq > cursor:
                issues.append({"kind": "orphan_or_inconsistent_receipt", "sequence": seq,
                               "repairable": False})
        previous = seq
    if lane == "feed" and not more and previous < upper:
        issues.append({"kind": "feed_sequence_gap", "first": previous+1, "last": upper,
                       "repairable": False})
    return {"schema": SCHEMA, "lane": lane, "checkpoint": cursor, "upper": upper,
            "next_after": previous if more else None, "complete": not more,
            "examined": len(rows), "issues": issues, "preview_only": True,
            "global_snapshot": False, "grants_authority": False}


def read_preview(path, **kwargs):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=1)) as con, con:
        con.execute("BEGIN")
        return preview(con, **kwargs)


def repair_missing_receipts(con, *, expected_cursor, candidates):
    """Explicit trusted native maintenance call, atomic and limited to receipts."""
    integer(expected_cursor)
    if type(candidates) is not list or not 1 <= len(candidates) <= MAX_PAGE:
        raise ValueError("invalid_repair_batch")
    cursor, _ = position(con)
    if cursor != expected_cursor:
        raise SubscriptionIntegrityError("reconciliation_checkpoint_changed")
    seen = set()
    repaired = 0
    for candidate in candidates:
        if type(candidate) is not dict or set(candidate) != {"sequence", "event_id"}:
            raise ValueError("invalid_repair_candidate")
        seq = integer(candidate["sequence"], minimum=1)
        event_id = candidate["event_id"]
        if type(event_id) is not str or not event_id or len(event_id)>240 or seq in seen or seq>cursor:
            raise ValueError("invalid_repair_candidate")
        seen.add(seq)
        source = con.execute("""SELECT f.event_id FROM world_subscription_feed f
            JOIN world_events e ON e.event_id=f.event_id AND e.event_type=f.event_type
            WHERE f.sequence=?""", (seq,)).fetchone()
        if source is None or source[0] != event_id:
            raise SubscriptionIntegrityError("repair_source_changed")
        existing = con.execute("SELECT sequence,event_id FROM world_subscription_receipt WHERE sequence=? OR event_id=?",
                               (seq,event_id)).fetchall()
        if existing:
            if len(existing)==1 and tuple(existing[0])==(seq,event_id):
                continue
            raise SubscriptionIntegrityError("repair_receipt_conflict")
        con.execute("INSERT INTO world_subscription_receipt VALUES(?,?,'reconstructed')", (seq,event_id))
        repaired += 1
    return {"schema": SCHEMA, "reconstructed_receipts": repaired, "checkpoint": cursor,
            "authoritative_state_mutated": False, "external_effect_replayed": False,
            "grants_authority": False}
