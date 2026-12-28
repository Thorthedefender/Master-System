"""Manual incident-review history on an explicitly supplied, dedicated database.

Records declared review observations only. No recovery action, notification,
authority decision, scheduler integration or claim of independent verification.
The caller owns the connection and supplies each review receipt digest.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import sqlite3

_STATES = ("DETECTED", "TRIAGED", "CONTAINED", "RECOVERED", "VERIFIED")
_MAX_REVISIONS = len(_STATES)
_ID = re.compile(r"[0-9a-f]{32}")
_DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class ReviewRecord:
    incident_id: str
    revision: int
    declared_state: str
    review_digest: str
    declared_postcondition_digest: str | None

    @property
    def independently_verified(self) -> bool:
        return False


def _exact(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _admit_connection(connection):
    if not isinstance(connection, sqlite3.Connection) or connection.in_transaction:
        raise ValueError("DEDICATED_IDLE_REVIEW_CONNECTION_REQUIRED")


def initialize(connection):
    """Create an explicitly new dedicated review database, never replace tables."""
    _admit_connection(connection)
    connection.execute("BEGIN IMMEDIATE")
    try:
        if connection.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            raise ValueError("REVIEW_DATABASE_NOT_EMPTY")
        connection.execute(
            """CREATE TABLE manual_incident_review (
                incident_id TEXT NOT NULL,
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 5),
                declared_state TEXT NOT NULL CHECK(declared_state IN
                    ('DETECTED','TRIAGED','CONTAINED','RECOVERED','VERIFIED')),
                review_digest TEXT NOT NULL,
                declared_postcondition_digest TEXT,
                PRIMARY KEY (incident_id, revision),
                UNIQUE(incident_id, review_digest),
                CHECK((declared_state = 'VERIFIED') =
                      (declared_postcondition_digest IS NOT NULL))
            ) WITHOUT ROWID"""
        )
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def _read(connection, incident_id):
    records = tuple(ReviewRecord(*row) for row in connection.execute(
        """SELECT incident_id, revision, declared_state, review_digest,
                  declared_postcondition_digest
           FROM manual_incident_review WHERE incident_id=?
           ORDER BY revision LIMIT ?""", (incident_id, _MAX_REVISIONS + 1)))
    if len(records) > _MAX_REVISIONS:
        raise ValueError("INCIDENT_HISTORY_INCONSISTENT")
    seen = set()
    for revision, record in enumerate(records, 1):
        if (record.incident_id != incident_id or type(record.revision) is not int
                or record.revision != revision or record.declared_state != _STATES[revision-1]
                or not _exact(record.review_digest, _DIGEST) or record.review_digest in seen
                or (record.declared_state == "VERIFIED" and
                    (not _exact(record.declared_postcondition_digest, _DIGEST)
                     or record.declared_postcondition_digest == record.review_digest))
                or (record.declared_state != "VERIFIED" and
                    record.declared_postcondition_digest is not None)):
            raise ValueError("INCIDENT_HISTORY_INCONSISTENT")
        seen.add(record.review_digest)
    return records


def history(connection, incident_id):
    """Return immutable declarations; never interpret their hashes as proof."""
    if not _exact(incident_id, _ID):
        raise ValueError("INVALID_INCIDENT_ID")
    return _read(connection, incident_id)


def append_review(connection, incident_id, *, expected_revision, declared_state,
                  review_digest, declared_postcondition_digest=None):
    """Append one manual observation only if the exact prior revision agrees."""
    _admit_connection(connection)
    if (not _exact(incident_id, _ID) or type(expected_revision) is not int
            or not 0 <= expected_revision < _MAX_REVISIONS
            or type(declared_state) is not str
            or declared_state != _STATES[expected_revision]
            or not _exact(review_digest, _DIGEST)):
        raise ValueError("INVALID_REVIEW_RECORD")
    if declared_state == "VERIFIED":
        if (not _exact(declared_postcondition_digest, _DIGEST)
                or declared_postcondition_digest == review_digest):
            raise ValueError("DISTINCT_DECLARED_POSTCONDITION_REQUIRED")
    elif declared_postcondition_digest is not None:
        raise ValueError("UNEXPECTED_POSTCONDITION")
    connection.execute("BEGIN IMMEDIATE")
    try:
        previous = _read(connection, incident_id)
        if len(previous) != expected_revision:
            raise ValueError("STALE_INCIDENT_REVISION")
        if review_digest in {record.review_digest for record in previous}:
            raise ValueError("REVIEW_RECEIPT_REUSED")
        record = ReviewRecord(incident_id, expected_revision+1, declared_state,
                              review_digest, declared_postcondition_digest)
        connection.execute(
            """INSERT INTO manual_incident_review
               (incident_id, revision, declared_state, review_digest,
                declared_postcondition_digest) VALUES (?, ?, ?, ?, ?)""",
            (record.incident_id, record.revision, record.declared_state,
             record.review_digest, record.declared_postcondition_digest))
        connection.commit()
        return record
    except BaseException:
        connection.rollback()
        raise
