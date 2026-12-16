"""GAP-018: offline, metadata-only intake for observed command misses.

No runtime/router imports, alias registration, dispatch, or source mutation.
An owner-supplied digest is a claim, not independent historical verification.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Any

MANIFEST_SCHEMA = "MSC-HISTORICAL-COMMAND-MISS-MANIFEST-1.0"
SCHEMA = "MSC-HISTORICAL-COMMAND-MISS-ASSESSMENT-1.0"
PHRASE_DIGEST_SCOPE = "EXACT_UTF8_NO_NORMALIZATION"
_SHA = re.compile(r"[0-9a-f]{64}")
_OUTCOMES = {"UNRECOGNIZED", "AMBIGUOUS", "GUARD_REJECTED", "RECOGNIZED"}
_LIFECYCLES = {"ACTIVE_SOURCE", "ABANDONED", "SUPERSEDED", "UNKNOWN"}
_MAX_OBSERVATIONS = 10000


def _label(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 500
            or value != value.strip() or any(ord(c) < 32 for c in value)):
        raise ValueError("GAP-018 invalid " + field)
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ValueError("GAP-018 invalid " + field)
    return value


def _timestamp(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("GAP-018 invalid observed_at")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("GAP-018 invalid observed_at") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("GAP-018 observed_at requires offset")
    return parsed.isoformat()


def _historical_claim(value: Any, project_id: str) -> dict | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {
        "project_id", "source_ref", "source_sha256", "phrase_sha256",
        "contract_ref", "lifecycle"
    }:
        raise ValueError("GAP-018 invalid historical evidence claim")
    if _label(value["project_id"], "historical project_id") != project_id:
        raise ValueError("GAP-018 mismatched historical project scope")
    lifecycle = value["lifecycle"]
    if not isinstance(lifecycle, str) or lifecycle not in _LIFECYCLES:
        raise ValueError("GAP-018 invalid historical lifecycle")
    contract = value["contract_ref"]
    if contract is not None:
        contract = _label(contract, "contract_ref")
    return {
        "project_id": project_id,
        "source_ref": _label(value["source_ref"], "historical source_ref"),
        "source_sha256": _digest(value["source_sha256"], "historical source_sha256"),
        "phrase_sha256": _digest(value["phrase_sha256"], "historical phrase_sha256"),
        "contract_ref": contract, "lifecycle": lifecycle,
    }


def assess_historical_command_misses(*, manifest: dict | None = None) -> dict[str, Any]:
    """Classify supplied observations, without accepting raw command text.

    The caller computes SHA-256 over exact phrase UTF-8 bytes (no case folding,
    whitespace or punctuation normalization) for both surfaces. A digest
    match does not imply that the native router would recognize either phrase.
    All evidence and outcome fields are unverified caller declarations.
    """
    result = {
        "schema": SCHEMA, "gap_id": "GAP-018", "transaction": 292,
        "gap_status": "OPEN_HISTORICAL_COMMAND_RECOVERY_LIMITATION",
        "severity": "MEDIUM", "phrase_digest_scope": PHRASE_DIGEST_SCOPE,
        "raw_chat_total": None, "historical_command_total": None,
        "historical_command_coverage_percent": None,
        "all_historical_commands_recovered": False,
        "source_bytes_verified": False, "historical_contract_verified": False,
        "native_recognition_verified": False, "alias_registration_performed": False,
        "command_execution_performed": False, "source_state_mutated": False,
        "owner_review_required": True, "native_authorization_guards_unchanged": True,
        "manifest_sha256": None, "project_id": None, "destination_build": None,
        "supplied_observation_count": None, "manual_review_candidate_count": None,
        "observations": None,
    }
    if manifest is None:
        result["status"] = "WAITING_FOR_OWNER_SUPPLIED_OBSERVATIONS"
        return result
    if not isinstance(manifest, dict) or set(manifest) != {
        "schema", "project_id", "destination_build", "phrase_digest_scope",
        "observations"
    } or manifest["schema"] != MANIFEST_SCHEMA:
        raise ValueError("GAP-018 invalid manifest envelope")
    if manifest["phrase_digest_scope"] != PHRASE_DIGEST_SCOPE:
        raise ValueError("GAP-018 exact UTF-8 digest scope required")
    project = _label(manifest["project_id"], "project_id")
    build = _label(manifest["destination_build"], "destination_build")
    rows = manifest["observations"]
    if not isinstance(rows, list) or len(rows) > _MAX_OBSERVATIONS:
        raise ValueError("GAP-018 bounded observation list required")
    reports = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "observation_id", "observed_at", "phrase_sha256", "outcome",
            "observation_ref", "observation_sha256", "historical_evidence"
        }:
            raise ValueError("GAP-018 invalid observation metadata")
        key = _label(row["observation_id"], "observation_id")
        if key in reports:
            raise ValueError("GAP-018 duplicate observation ID")
        stamp = _timestamp(row["observed_at"])
        phrase = _digest(row["phrase_sha256"], "phrase_sha256")
        ref = _label(row["observation_ref"], "observation_ref")
        digest = _digest(row["observation_sha256"], "observation_sha256")
        outcome = row["outcome"]
        if not isinstance(outcome, str) or outcome not in _OUTCOMES:
            raise ValueError("GAP-018 invalid observed outcome")
        evidence = _historical_claim(row["historical_evidence"], project)
        exact_match = evidence is not None and evidence["phrase_sha256"] == phrase
        if outcome == "RECOGNIZED":
            status = "NO_RECOGNITION_MISS_REPORTED"
        elif outcome == "GUARD_REJECTED":
            status = "PRESERVE_NATIVE_GUARD_REJECTION"
        elif outcome == "AMBIGUOUS":
            status = "CONTEXT_REVIEW_REQUIRED_NOT_ALIAS_CANDIDATE"
        elif evidence is None:
            status = "OPEN_NO_HISTORICAL_SOURCE_CLAIM"
        elif not exact_match:
            status = "OPEN_HISTORICAL_PHRASE_DIGEST_MISMATCH"
        elif evidence["lifecycle"] in {"ABANDONED", "SUPERSEDED"}:
            status = "RETAIN_HISTORICAL_INACTIVE_DO_NOT_RESTORE"
        elif evidence["lifecycle"] != "ACTIVE_SOURCE":
            status = "OPEN_HISTORICAL_LIFECYCLE_UNKNOWN"
        elif evidence["contract_ref"] is None:
            status = "OPEN_MISSING_HISTORICAL_CONTRACT_REFERENCE"
        else:
            status = "MANUAL_SOURCE_AND_PARITY_REVIEW_CANDIDATE"
        reports[key] = {
            "observation_id": key, "observed_at": stamp,
            "phrase_sha256": phrase, "reported_outcome": outcome,
            "observation_ref": ref, "observation_sha256": digest,
            "historical_evidence_claim": evidence,
            "exact_phrase_digest_claims_match": exact_match,
            "status": status, "alias_authorized": False,
            "historical_equivalence_verified": False,
        }
    output = [reports[key] for key in sorted(reports)]
    result.update({
        "status": "BOUNDED_OBSERVATIONS_ASSESSED_GAP_REMAINS_OPEN",
        "manifest_sha256": hashlib.sha256(json.dumps(
            manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False).encode("utf-8")).hexdigest(),
        "project_id": project, "destination_build": build,
        "supplied_observation_count": len(output),
        "manual_review_candidate_count": sum(
            row["status"] == "MANUAL_SOURCE_AND_PARITY_REVIEW_CANDIDATE"
            for row in output),
        "observations": output,
    })
    return result
