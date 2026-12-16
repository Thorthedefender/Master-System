"""PR37-019: native world-event subscription with atomic local receipts.

A fixed consumer tracks event metadata only. It does not dispatch, copy
payloads, update authoritative world state or acknowledge an external broker.
Legacy events before installation are deliberately outside the feed.
"""
from contextlib import closing
import sqlite3

SCHEMA = "MSC-WORLD-SUBSCRIPTION-1.0"
CONSUMER = "master.world.audit"
MAX_PAGE = 100


class SubscriptionIntegrityError(RuntimeError):
    pass


def integer(value, *, minimum=0, maximum=9223372036854775807):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("invalid_subscription_integer")
    return value


def install(con):
    # Caller owns the migration transaction; do not executescript/commit here.
    con.execute("""CREATE TABLE IF NOT EXISTS world_subscription_feed (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE, event_type TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS world_subscription_checkpoint (
        consumer TEXT PRIMARY KEY CHECK(consumer='master.world.audit'),
        cursor INTEGER NOT NULL CHECK(cursor>=0))""")
    con.execute("""CREATE TABLE IF NOT EXISTS world_subscription_receipt (
        sequence INTEGER PRIMARY KEY,
        event_id TEXT NOT NULL UNIQUE,
        disposition TEXT NOT NULL CHECK(disposition IN ('consumed','reconstructed')),
        FOREIGN KEY(sequence) REFERENCES world_subscription_feed(sequence))""")
    con.execute("INSERT OR IGNORE INTO world_subscription_checkpoint VALUES(?,0)", (CONSUMER,))
    con.execute("""CREATE TRIGGER IF NOT EXISTS world_subscription_capture
        AFTER INSERT ON world_events BEGIN
        INSERT INTO world_subscription_feed(event_id,event_type)
        VALUES(NEW.event_id,NEW.event_type);
        END""")


def position(con):
    row = con.execute("SELECT cursor FROM world_subscription_checkpoint WHERE consumer=?",
                      (CONSUMER,)).fetchone()
    if row is None:
        raise SubscriptionIntegrityError("checkpoint_missing")
    cursor = row[0]
    # The allocator high-water mark survives deleted tail rows; never mistake
    # missing events for a fully drained stream.
    head = con.execute("SELECT COALESCE(MAX(seq),0) FROM sqlite_sequence WHERE name='world_subscription_feed'").fetchone()[0]
    max_row = con.execute("SELECT COALESCE(MAX(sequence),0) FROM world_subscription_feed").fetchone()[0]
    if max_row > head:
        raise SubscriptionIntegrityError("feed_allocator_inconsistent")
    if cursor > head:
        raise SubscriptionIntegrityError("checkpoint_ahead_of_feed")
    return cursor, head


def report(con):
    cursor, head = position(con)
    return {"schema": SCHEMA, "consumer": CONSUMER, "cursor": cursor,
            "head": head, "sequence_lag": head-cursor,
            "scope": "native_world_event_metadata_since_install",
            "historical_backfill": False, "external_delivery": False,
            "grants_authority": False}


def read_status(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=1)) as con, con:
        con.execute("BEGIN")
        return report(con)


def advance(con, *, expected_cursor, limit=50):
    """Caller owns an open write transaction; receipts and cursor commit together."""
    integer(expected_cursor)
    integer(limit, minimum=1, maximum=MAX_PAGE)
    cursor, head = position(con)
    if expected_cursor != cursor:
        return {**report(con), "ok": False, "error": "stale_subscription_cursor",
                "processed": 0, "mutation_held": True}
    rows = con.execute("""SELECT f.sequence,f.event_id,e.event_id,e.event_type,f.event_type
        FROM world_subscription_feed f LEFT JOIN world_events e ON e.event_id=f.event_id
        WHERE f.sequence>? ORDER BY f.sequence LIMIT ?""", (cursor, limit)).fetchall()
    for sequence, event_id, native_id, native_type, feed_type in rows:
        if native_id is None or native_type != feed_type:
            raise SubscriptionIntegrityError("feed_native_event_missing_or_mismatched")
        if sequence != cursor + 1:
            raise SubscriptionIntegrityError("feed_sequence_gap")
        # No INSERT OR IGNORE: an unexpected existing receipt indicates drift.
        if con.execute("SELECT 1 FROM world_subscription_receipt WHERE sequence=? OR event_id=?",
                       (sequence,event_id)).fetchone():
            raise SubscriptionIntegrityError("receipt_ahead_of_checkpoint")
        con.execute("INSERT INTO world_subscription_receipt VALUES(?,?,'consumed')",
                    (sequence,event_id))
        cursor = sequence
    if len(rows) < limit and cursor != head:
        raise SubscriptionIntegrityError("feed_tail_gap")
    changed = con.execute("UPDATE world_subscription_checkpoint SET cursor=? WHERE consumer=? AND cursor=?",
                          (cursor, CONSUMER, expected_cursor)).rowcount
    if changed != 1:
        raise SubscriptionIntegrityError("checkpoint_compare_and_swap_failed")
    return {**report(con), "ok": True, "processed": len(rows)}
