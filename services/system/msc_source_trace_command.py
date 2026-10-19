"""CAP-017 / CMD-018: native source/provenance trace without correction writeback.

An event or derived decision identifier is an inspection target, not proof
that a free-text claim is grounded by its content. Check exact native source
hashes and disclose bounded lineage references. Any corrective change must
use the independently validated, append-only native correction API.
"""
from __future__ import annotations

import datetime as dt
import hashlib
from typing import Any

SCHEMA = "MSC-SOURCE-TRACE-COMMAND-1.0"
CAPABILITY = "CAP-017"
AUDIT_UNIT = "LT-AUDIT-MIG-017"
COMMANDS = frozenset({
    "where did that come from?", "where did that come from",
    "source it", "show source", "trace source",
})
MAX_CLAIM_BYTES = 4096
MAX_ROWS = 20
MAX_VERIFY_BYTES = 2_000_000


def _id(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("CAP-017 requires bounded " + field)
    return value


def _instant(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value or len(value) > 120:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (parsed.astimezone(dt.timezone.utc)
            if parsed.tzinfo is not None and parsed.utcoffset() is not None
            else None)


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _bounded_corrections(con: Any, relation_id: str, event_id: str | None,
                         decision_id: str | None, cutoff: dt.datetime | None) -> dict[str, Any]:
    # Neither a correction record nor a user statement authenticates the
    # correction's semantic correctness; status is preserved verbatim.
    user = []
    if event_id or decision_id:
        clauses = []
        args: list[Any] = [relation_id]
        if event_id:
            clauses.append("target_event_id=?")
            args.append(event_id)
        if decision_id:
            clauses.append("target_decision_id=?")
            args.append(decision_id)
        records = con.execute(
            "SELECT correction_id,correction_event_id,target_event_id,"
            "target_decision_id,derived_decision_id,status,created_at "
            "FROM user_corrections WHERE relation_id=? AND (" +
            " OR ".join(clauses) + ") ORDER BY created_at,correction_id LIMIT ?",
            [*args,MAX_ROWS+1],
        ).fetchall()
        if cutoff is not None:
            # Incomplete/unknown correction time is not backdated.
            records = [row for row in records
                       if (instant := _instant(row["created_at"])) is not None
                       and instant <= cutoff]
        user = [{
            "correction_id": row["correction_id"],
            "correction_event_id": row["correction_event_id"],
            "target_event_id": row["target_event_id"],
            "target_decision_id": row["target_decision_id"],
            "derived_decision_id": row["derived_decision_id"],
            "native_status": row["status"],
            "created_at": row["created_at"],
            "semantic_correction_independently_verified": False,
        } for row in records[:MAX_ROWS]]
        user_truncated = len(records)>MAX_ROWS
    else:
        user_truncated = False
    text = []
    if event_id:
        records = con.execute(
            "SELECT sequence_id,original_event_id,correction_event_id,"
            "classification,interpretation_status,created_at "
            "FROM evidence_text_correction_sequences WHERE relation_id=?"
            " AND (original_event_id=? OR correction_event_id=?)"
            " ORDER BY created_at,sequence_id LIMIT ?",
            (relation_id,event_id,event_id,MAX_ROWS+1),
        ).fetchall()
        if cutoff is not None:
            records = [row for row in records
                       if (instant := _instant(row["created_at"])) is not None
                       and instant <= cutoff]
        text = [{
            "sequence_id": row["sequence_id"],
            "original_event_id": row["original_event_id"],
            "correction_event_id": row["correction_event_id"],
            "classification": row["classification"],
            "interpretation_status": row["interpretation_status"],
            "created_at": row["created_at"],
            "source_text_mutated": False,
            "semantic_correction_independently_verified": False,
        } for row in records[:MAX_ROWS]]
        text_truncated = len(records)>MAX_ROWS
    else:
        text_truncated = False
    return {
        "user_corrections": user,
        "user_correction_inventory_truncated": user_truncated,
        "text_correction_sequences": text,
        "text_correction_inventory_truncated": text_truncated,
        "correction_is_not_evidence_of_original_claim_truth": True,
    }


def execute_source_trace_command(
    *, command: str, relation_id: str, claim: str,
    target_kind: str, target_id: str, knowledge_cutoff: str | None,
    store: Any,
) -> dict[str, Any]:
    if (not isinstance(command, str) or len(command) > 128
            or " ".join(command.strip().casefold().split()).rstrip("!.")
            not in {v.rstrip("!.") for v in COMMANDS}):
        raise ValueError("unsupported CAP-017 source-trace command")
    relation_id = _id(relation_id, "relation_id")
    target_id = _id(target_id, "target_id")
    if target_kind not in ("event", "decision"):
        raise ValueError("CAP-017 target_kind must be event or decision")
    if (not isinstance(claim, str) or not claim.strip()
            or len(claim.encode("utf-8")) > MAX_CLAIM_BYTES):
        raise ValueError("CAP-017 nonblank bounded claim required")
    cutoff = _instant(knowledge_cutoff) if knowledge_cutoff is not None else None
    if knowledge_cutoff is not None and cutoff is None:
        raise ValueError("CAP-017 timezone-aware knowledge_cutoff required")
    store.get_relation(relation_id)

    with store.connect() as con:
        decision = None
        if target_kind == "decision":
            row = con.execute(
                "SELECT decision_id,relation_id,event_id,engine,decision_kind,"
                "version,source_tier,model_epoch,record_schema,decision_schema,"
                "architecture_version,record_fingerprint,decision_json,source_json,"
                "prestate_json,accepted,active,supersedes_decision_id,"
                "superseded_by_decision_id,created_at "
                "FROM derived_decisions WHERE decision_id=? AND relation_id=?",
                (target_id,relation_id),
            ).fetchone()
            if row is None:
                raise ValueError("CAP-017 target not found in relation scope")
            item = dict(row)
            if cutoff is not None:
                clock = _instant(item["created_at"])
                if clock is None or clock > cutoff:
                    return _withheld(relation_id,target_kind,target_id,knowledge_cutoff,
                                     "DECISION_NOT_KNOWABLE_AT_CUTOFF")
            decision = {
                k:item[k] for k in (
                    "decision_id","event_id","engine","decision_kind","version",
                    "source_tier","model_epoch","record_schema","decision_schema",
                    "architecture_version","accepted","active",
                    "supersedes_decision_id","superseded_by_decision_id","created_at")
            }
            decision.update({
                "stored_record_fingerprint": item["record_fingerprint"] or None,
                "record_fingerprint_recomputed_and_verified": False,
                "decision_payload_sha256": _sha(item["decision_json"]),
                "source_descriptor_sha256": _sha(item["source_json"]),
                "prestate_descriptor_sha256": _sha(item["prestate_json"]),
                "source_descriptor_semantically_authenticated": False,
                "decision_semantics_verified": False,
            })
            event_id = item["event_id"]
        else:
            event_id = target_id
        event = None
        if event_id is not None:
            row = con.execute(
                "SELECT event_id,relation_id,ingest_sequence,source_kind,"
                "source_ref,source_revision_id,evidence_unit_id,event_origin,"
                "source_tier,runtime_eligible,modality,event_time,"
                "available_to_engine_at,ingested_at,supersedes_event_id "
                "FROM evidence_events WHERE event_id=? AND relation_id=?",
                (event_id,relation_id),
            ).fetchone()
            if row is None:
                if target_kind == "event":
                    raise ValueError("CAP-017 target not found in relation scope")
            else:
                event = dict(row)
        if event is not None:
            clock_fields = ("event_time","available_to_engine_at","ingested_at")
            clock_values = [_instant(event[k]) for k in clock_fields]
            if any(value is None for value in clock_values):
                return _withheld(relation_id,target_kind,target_id,knowledge_cutoff,
                                 "EVENT_SOURCE_CLOCK_UNRESOLVED")
            if cutoff is not None and (clock_values[1]>cutoff or clock_values[2]>cutoff):
                return _withheld(relation_id,target_kind,target_id,knowledge_cutoff,
                                 "EVENT_NOT_KNOWABLE_AT_CUTOFF")
            source_identity = {
                "source_kind":event["source_kind"],
                "source_ref":event["source_ref"],
                "source_revision_id":event["source_revision_id"],
                "evidence_unit_id":event["evidence_unit_id"],
            }
            ref_fields = "|".join(
                str(source_identity[k]) for k in
                ("source_kind","source_ref","source_revision_id","evidence_unit_id")
            )
            provenance = {
                "event_id":event_id,
                "ingest_sequence":event["ingest_sequence"],
                "source_identity_sha256":_sha(ref_fields),
                "source_ref_sha256":_sha(event["source_ref"]),
                "source_tier":event["source_tier"],
                "event_origin":event["event_origin"],
                "runtime_eligible":bool(event["runtime_eligible"]),
                "modality":event["modality"],
                "event_time":event["event_time"],
                "available_to_engine_at":event["available_to_engine_at"],
                "ingested_at":event["ingested_at"],
                "supersedes_event_id":event["supersedes_event_id"],
                "source_ref_authenticity_verified":False,
                "original_source_pixels_or_external_artifact_verified":False,
            }
            payload = con.execute(
                "SELECT raw_text,raw_text_sha256,utf8_byte_length,"
                "normalized_text,normalized_text_sha256,text_payload_id "
                "FROM evidence_text_payloads WHERE relation_id=? AND event_id=?",
                (relation_id,event_id),
            ).fetchone()
            if payload is None:
                text_integrity = {
                    "status":"NATIVE_EXACT_TEXT_NOT_STORED_FOR_EVENT",
                    "raw_text_hash_verified":False,
                    "normalized_text_hash_verified":False,
                    "raw_text_disclosed":False,
                }
            else:
                size = len(payload["raw_text"].encode("utf-8"))
                within = size <= MAX_VERIFY_BYTES
                hash_ok = within and _sha(payload["raw_text"])==payload["raw_text_sha256"]
                len_ok = within and size == payload["utf8_byte_length"]
                normalized = payload["normalized_text"]
                normalized_ok = (
                    normalized is None and payload["normalized_text_sha256"] is None
                    or (within and normalized is not None
                        and len(normalized.encode("utf-8")) <= MAX_VERIFY_BYTES
                        and _sha(normalized)==payload["normalized_text_sha256"])
                )
                text_integrity = {
                    "status":("NATIVE_TEXT_HASH_AND_LENGTH_MATCH"
                              if hash_ok and len_ok and normalized_ok
                              else "TEXT_INTEGRITY_UNVERIFIED_OR_CONFLICT"),
                    "text_payload_id":payload["text_payload_id"],
                    "raw_text_sha256":payload["raw_text_sha256"],
                    "raw_text_hash_verified":bool(hash_ok and len_ok),
                    "normalized_text_hash_verified":bool(normalized_ok),
                    "raw_text_disclosed":False,
                    "external_origin_authenticity_verified":False,
                }
        else:
            provenance = None
            text_integrity = {
                "status":"DERIVED_DECISION_HAS_NO_NATIVE_EVENT_LINK",
                "raw_text_hash_verified":False,
                "normalized_text_hash_verified":False,
                "raw_text_disclosed":False,
            }
        consumers = []
        if event_id and event is not None:
            rows = con.execute(
                "SELECT decision_id,engine,decision_kind,version,accepted,active,"
                "created_at FROM derived_decisions WHERE relation_id=? AND event_id=?"
                " ORDER BY created_at,decision_id LIMIT ?",
                (relation_id,event_id,MAX_ROWS+1),
            ).fetchall()
            if cutoff is not None:
                rows = [r for r in rows if
                        (stamp := _instant(r["created_at"])) is not None
                        and stamp <= cutoff]
            consumers = [{
                "decision_id":row["decision_id"],
                "engine":row["engine"],
                "decision_kind":row["decision_kind"],
                "version":row["version"],
                "accepted":bool(row["accepted"]),
                "active":bool(row["active"]),
                "source_semantics_verified":False,
            } for row in rows[:MAX_ROWS]]
            consumers_truncated = len(rows)>MAX_ROWS
        else:
            consumers_truncated = False
        corrections = _bounded_corrections(con,relation_id,event_id,
                                           decision["decision_id"] if decision else None,
                                           cutoff)
    grounding = (
        "NATIVE_TEXT_HASH_VERIFIED_CLAIM_SEMANTICS_UNKNOWN"
        if text_integrity["status"]=="NATIVE_TEXT_HASH_AND_LENGTH_MATCH"
        else "INSUFFICIENT_OR_CONFLICTING_SOURCE_HASH_EVIDENCE"
    )
    return {
        "ok":True,"schema":SCHEMA,
        "source_capability":CAPABILITY,"audit_unit":AUDIT_UNIT,
        "relation_id":relation_id,"target_kind":target_kind,"target_id":target_id,
        "command":command,
        "status":"BOUNDED_SOURCE_TRACE_NO_SEMANTIC_PROOF",
        "claim_under_review":claim,
        "claim_sha256":_sha(claim),
        "claim_proved_by_source":False,
        "claim_refuted_by_source":False,
        "semantic_claim_support":"UNDETERMINED_REQUIRES_EXACT_SOURCE_RECHECK",
        "source_integrity_status":grounding,
        "knowledge_cutoff":knowledge_cutoff,
        "epistemic_cutoff_policy":"AvailableToEngineAt_AND_IngestedAt",
        "native_event_provenance":provenance,
        "text_payload_integrity":text_integrity,
        "native_derived_decision_reference":decision,
        "native_derived_consumers":consumers,
        "consumers_inventory_truncated":consumers_truncated,
        "existing_correction_lineage":corrections,
        "correction_route":{
            "status":"INDEPENDENT_SOURCE_RECHECK_AND_OWNER_VALIDATION_REQUIRED",
            "native_api":"RelationalCalibrationStore.record_user_correction",
            "auto_invoke":False,
            "original_source_mutated":False,
            "unsupported_claim_auto_corrected":False,
            "existing_corrections_semantically_revalidated":False,
        },
        "inventory_complete":False,
        "full_source_project_parity_verified":False,
        "owner_acceptance_verified":False,
        "github_actions_started":False,
        "authority":{
            "read_only":True,
            "runs_source_decoder_or_ocr":False,
            "writes_native_evidence_or_corrections":False,
            "writes_new_derived_decision":False,
            "changes_live_formal_historical_wall":False,
            "changes_eod_calibration_gates_or_consent":False,
            "promotes_derived_source_or_dashboard_to_evidence":False,
            "source_hash_proves_claim_semantics":False,
        },
    }


def _withheld(relation_id: str,target_kind: str,target_id: str,
              cutoff: str | None,reason: str) -> dict[str, Any]:
    return {
        "ok":True,"schema":SCHEMA,"source_capability":CAPABILITY,
        "audit_unit":AUDIT_UNIT,"relation_id":relation_id,
        "target_kind":target_kind,"target_id":target_id,
        "status":"SOURCE_PROVENANCE_WITHHELD","reason":reason,
        "knowledge_cutoff":cutoff,"claim_proved_by_source":False,
        "native_event_provenance":None,"native_derived_decision_reference":None,
        "source_project_parity_verified":False,
        "writes_native_evidence_or_corrections":False,
        "github_actions_started":False,
    }
