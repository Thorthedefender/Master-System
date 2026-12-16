"""CAP-013/CMD-014 guarded recalibration archaeology and review request.

This is NOT a recalibration runner. It pins only verified *stored record*
references for an owner decision under AUTH-034 migration freeze. It does not
stage candidates, execute historical replay, or promote calibration.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from typing import Any

SCHEMA = "MSC-RECALIBRATE-COMMAND-1.0"
CAPABILITY = "CAP-013"
AUDIT_UNIT = "LT-AUDIT-MIG-013"
COMMANDS = {"recalibrate"}
MAX_ID = 128


def _id(value: Any, name: str, *, optional: bool = False) -> str | None:
    if optional and value is None:
        return None
    if (not isinstance(value, str) or not value or len(value) > MAX_ID
            or value != value.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("CAP-013 requires bounded " + name)
    return value


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _row(store: Any, table: str, key: str, identifier: str) -> dict[str, Any]:
    # table and key are constants at every call site; never user-selected SQL.
    with store.connect() as con:
        record = con.execute(
            "SELECT * FROM " + table + " WHERE " + key + "=?",
            (identifier,),
        ).fetchone()
    if record is None:
        raise ValueError("CAP-013 referenced calibration record is unavailable")
    return dict(record)


def _verified_stored(item: dict[str, Any]) -> dict[str, Any]:
    snapshot = json.loads(item["snapshot_json"])
    if (item["intent_sha256"] != _hash(json.loads(item["intent_json"]))
            or item["snapshot_sha256"] != _hash(snapshot)
            or item["status"] != "PENDING_OWNER_CALIBRATION_REVIEW"
            or not isinstance(snapshot, dict)
            or snapshot.get("replay_executed_by_command") is not False
            or snapshot.get("promotion_executed_by_command") is not False
            or snapshot.get("migration_freeze_cleared") is not False):
        raise RuntimeError("CAP-013 review request failed immutable readback")
    return snapshot


def execute_recalibrate_command(
    *, command: str, relation_id: str, request_id: str,
    source_lineage_id: str, candidate_evaluation_id: str | None,
    validation_id: str | None, confirm_review: bool, store: Any,
    candidate_staging: Any, replay_validation: Any, append_only_promotion: Any,
) -> dict[str, Any]:
    if (not isinstance(command, str) or len(command) > 80
            or " ".join(command.strip().casefold().split()).rstrip(".!") not in COMMANDS):
        raise ValueError("unsupported CAP-013 recalibrate command")
    relation_id = _id(relation_id, "relation_id")
    request_id = _id(request_id, "request_id")
    source_lineage_id = _id(source_lineage_id, "source_lineage_id")
    candidate_evaluation_id = _id(candidate_evaluation_id, "candidate_evaluation_id", optional=True)
    validation_id = _id(validation_id, "validation_id", optional=True)
    if validation_id and not candidate_evaluation_id:
        raise ValueError("CAP-013 validation requires a pinned candidate")
    if type(confirm_review) is not bool or not confirm_review:
        raise PermissionError("CAP-013 explicit review-only confirmation required")

    intent = dict(relation_id=relation_id, request_id=request_id,
                  source_lineage_id=source_lineage_id,
                  candidate_evaluation_id=candidate_evaluation_id,
                  validation_id=validation_id)
    intent_hash = _hash(intent)
    store.get_relation(relation_id)
    with store.connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS cap013_recalibration_reviews (
                review_id TEXT PRIMARY KEY,
                relation_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                intent_json TEXT NOT NULL,
                intent_sha256 TEXT NOT NULL,
                snapshot_json TEXT NOT NULL,
                snapshot_sha256 TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(relation_id,request_id)
            )
        """)
        previous = con.execute(
            "SELECT * FROM cap013_recalibration_reviews WHERE relation_id=? AND request_id=?",
            (relation_id, request_id),
        ).fetchone()
        if previous is not None:
            saved = dict(previous)
            snapshot = _verified_stored(saved)
            if saved["intent_sha256"] != intent_hash:
                raise ValueError("CAP-013 request_id already bound to different calibration references")
            return {**snapshot, "review_id": saved["review_id"],
                    "review_sha256": saved["snapshot_sha256"], "deduplicated": True}

    # Canonical native lineage guard: promoted, immutable Learning Thor source,
    # matching semantic schema and freeze rules; not an invented fresh profile.
    lineage = candidate_staging._load_lineage(
        relation_id=relation_id, source_lineage_id=source_lineage_id)
    if (lineage["relation_id"] != relation_id
            or lineage["lineage_id"] != source_lineage_id):
        raise ValueError("CAP-013 source lineage scope mismatch")
    current_head = append_only_promotion.current_head(relation_id)
    candidate_exists = False
    validation_exists = False
    replay_pass_claim = False
    eligible_claim = False
    if candidate_evaluation_id:
        candidate = _row(store, "calibration_candidate_staging_evaluations",
                         "evaluation_id", candidate_evaluation_id)
        if (candidate["relation_id"] != relation_id
                or candidate["source_lineage_id"] != source_lineage_id
                or not candidate_staging.verify_evaluation(candidate_evaluation_id).get("ok")):
            raise ValueError("CAP-013 candidate scope or integrity mismatch")
        candidate_exists = bool(candidate["candidate_staged"])
    if validation_id:
        validation = _row(store, "calibration_historical_replay_validations",
                          "validation_id", validation_id)
        if (validation["relation_id"] != relation_id
                or validation["source_lineage_id"] != source_lineage_id
                or validation["candidate_evaluation_id"] != candidate_evaluation_id
                or not replay_validation.verify_validation(validation_id).get("ok")):
            raise ValueError("CAP-013 replay record scope or integrity mismatch")
        validation_exists = True
        replay_pass_claim = bool(validation["historical_replay_passed"])
        eligible_claim = bool(validation["promotion_eligible"])

    # Snapshot is redacted. Native verification is only receipt integrity;
    # independent historical parity, authorization and live acceptance remain open.
    snapshot = {
        "ok": True, "schema": SCHEMA,
        "source_capability": CAPABILITY, "audit_unit": AUDIT_UNIT,
        "relation_id": relation_id, "request_id": request_id,
        "status": "PENDING_OWNER_CALIBRATION_REVIEW",
        "source_lineage_id": source_lineage_id,
        "source_version": lineage["version"],
        "source_horizon": lineage["source_horizon"],
        "semantic_schema": lineage["semantic_schema"],
        "source_ref_sha256": hashlib.sha256(lineage["source_ref"].encode("utf-8")).hexdigest(),
        "current_head_kind": current_head.get("head_kind", "UNKNOWN"),
        "current_head_version": current_head.get("live_version"),
        "candidate_evaluation_id": candidate_evaluation_id,
        "candidate_record_integrity_verified": bool(candidate_evaluation_id),
        "candidate_staged_in_prior_native_record": candidate_exists,
        "validation_id": validation_id,
        "validation_record_integrity_verified": validation_exists,
        "prior_replay_record_claims_pass": replay_pass_claim,
        "prior_replay_record_claims_promotion_eligible": eligible_claim,
        "independent_historical_replay_parity_verified": False,
        "owner_promotion_decision_verified": False,
        "source_project_parity_verified": False,
        "replay_executed_by_command": False,
        "candidate_staged_by_command": False,
        "promotion_executed_by_command": False,
        "calibration_head_mutated": False,
        "wall_or_formal_eod_mutated": False,
        "evidence_or_consent_mutated": False,
        "migration_freeze_cleared": False,
        "github_actions_started": False,
        "next_gate": ("OWNER_REVIEW_PRIOR_NATIVE_VALIDATION" if validation_exists
                      else "PIN_VERIFIED_NATIVE_HISTORICAL_REPLAY" if candidate_evaluation_id
                      else "CALIBRATION_ARCHAEOLOGY_AND_CANDIDATE_REVIEW"),
        "uncertainty": "Stored integrity is not independent replay success or owner approval.",
    }
    snapshot_hash = _hash(snapshot)
    review_id = "cap013-review-" + uuid.uuid4().hex
    with store.connect() as con:
        con.execute("""
            INSERT OR IGNORE INTO cap013_recalibration_reviews
            (review_id,relation_id,request_id,intent_json,intent_sha256,
             snapshot_json,snapshot_sha256,status,created_at)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (review_id,relation_id,request_id,
              json.dumps(intent,sort_keys=True),intent_hash,
              json.dumps(snapshot,sort_keys=True),snapshot_hash,
              "PENDING_OWNER_CALIBRATION_REVIEW",
              dt.datetime.now(dt.timezone.utc).isoformat()))
        inserted = con.execute("SELECT changes()").fetchone()[0] == 1
        item = dict(con.execute(
            "SELECT * FROM cap013_recalibration_reviews WHERE relation_id=? AND request_id=?",
            (relation_id,request_id)).fetchone())
    saved_snapshot = _verified_stored(item)
    if item["intent_sha256"] != intent_hash:
        raise ValueError("CAP-013 request ID collision with different intent")
    return {**saved_snapshot, "review_id": item["review_id"],
            "review_sha256": item["snapshot_sha256"], "deduplicated": not inserted}
