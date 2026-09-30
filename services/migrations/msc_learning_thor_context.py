"""Learning Thor lower-tier longitudinal reports -> MSC Context/Manual priors.

This adapter preserves user-reported longitudinal context as Tier-2 manual
evidence. It does not convert reports into direct observations, hidden-state
truth, relationship-state deltas, consent, selection, or enactment.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from services.ingest.msc_source_tier import (
    assign_source_tier,
    authoritative_source_tier,
)


SCHEMA = "MSC-LEARNING-THOR-CONTEXT-MATERIALIZATION-1.0"
CANDIDATE_SCHEMA = "MSC-LT-LONGITUDINAL-REPORT-CANDIDATE-1.0"
FEATURE_TYPE = "learning_thor.longitudinal_report_artifact"


def _slug(value: Any) -> str:
    clean = re.sub(
        r"[^a-z0-9]+",
        "_",
        str(value or "").strip().casefold(),
    ).strip("_")
    return clean[:120] or "user_longitudinal_report"


def extract_learning_thor_longitudinal_report_candidate(
    text: str,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    """Extract only explicitly labeled user-report sections from Growth Tracker.

    Free-form tracker prose is not semantically guessed into a report. A source
    heading/label must explicitly identify the payload as a longitudinal/user
    report or manual context before this candidate exists.
    """
    source_text = str(text or "")
    path = str(relative_path or "").replace("\\", "/")
    basename = path.rsplit("/", 1)[-1]
    date_match = re.search(
        r"(?i)daily[ _-]+growth[ _-]+tracker[ _-]+"
        r"(20\d{2}-\d{2}-\d{2})\.md$",
        basename,
    )
    if date_match is None:
        return None

    title = None
    report_text = None
    marker = None
    heading_pattern = re.compile(
        r"(?mi)^#{2,4}\s+([^\n]*(?:"
        r"longitudinal\s+report|user\s+report|reported\s+context|"
        r"manual\s+context"
        r")[^\n]*)\s*$"
    )
    heading = heading_pattern.search(source_text)
    if heading is not None:
        title = heading.group(1).strip()
        body_start = heading.end()
        if body_start < len(source_text) and source_text[body_start] == "\n":
            body_start += 1
        next_heading = re.search(
            r"(?m)^#{1,4}\s+",
            source_text[body_start:],
        )
        body_end = (
            body_start + next_heading.start()
            if next_heading is not None
            else len(source_text)
        )
        report_text = source_text[body_start:body_end].strip("\n")
        marker = "explicit_report_heading"
    else:
        inline = re.search(
            r"(?mi)^\*\*(user\s+longitudinal\s+report|"
            r"longitudinal\s+report|user\s+report|reported\s+context|"
            r"manual\s+context):\*\*\s*(.+?)\s*$",
            source_text,
        )
        if inline is not None:
            title = inline.group(1).strip()
            report_text = inline.group(2)
            marker = "explicit_report_label"

    if not report_text or not report_text.strip():
        return None

    payload = report_text
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    tier_assignment = assign_source_tier(
        declared_source_tier="LONGITUDINAL_REPORT",
        artifact_class="USER_REPORT",
        raw_source=False,
        trusted_manifest=False,
        source_kind="user_longitudinal_report",
        content_origin="owner_report",
    )
    if authoritative_source_tier(tier_assignment) != "tier2":
        raise ValueError("longitudinal report source-tier contract changed")

    return {
        "schema": CANDIDATE_SCHEMA,
        "status": "candidate_ready",
        "relative_path": path,
        "source_date": date_match.group(1),
        "source_contract": (
            "LT-DAILY-GROWTH-TRACKER-" + date_match.group(1)
        ),
        "report_key": _slug(title),
        "report_label": title,
        "report_text": payload,
        "report_text_sha256": digest,
        "report_text_exact_within_section": True,
        "report_marker_basis": marker,
        "report_origin": "user_longitudinal_report",
        "source_tier_assignment": tier_assignment,
        "source_tier": "tier2",
        "owner_review_required": True,
        "authoritative": False,
        "direct_observation": False,
        "hidden_state_truth": False,
        "counterpart_state_mutation": False,
        "wall_state_mutation": False,
        "gate_state_mutation": False,
        "calibration_state_mutation": False,
        "may_independently_raise_r_or_s": False,
        "may_prove_romance": False,
        "may_prove_exclusivity": False,
        "may_prove_partner_choice": False,
        "may_prove_consent": False,
        "corroboration_required_for_stronger_claims": True,
    }


def _existing_context(
    relational_store: Any,
    *,
    relation_id: str,
    context_key: str,
    source_ref: str,
) -> dict[str, Any] | None:
    connect = getattr(relational_store, "connect", None)
    if not callable(connect):
        return None
    with connect() as c:
        row = c.execute(
            """
            SELECT * FROM context_records
            WHERE relation_id=? AND context_key=? AND source_ref=?
            ORDER BY created_at DESC LIMIT 1
            """,
            (relation_id, context_key, source_ref),
        ).fetchone()
    if row is None:
        return None
    item = dict(row)
    try:
        item["value"] = json.loads(item.pop("value_json"))
    except (KeyError, json.JSONDecodeError, TypeError):
        item["value"] = None
    return item


def materialize_learning_thor_longitudinal_report(
    observation: dict[str, Any],
    *,
    source: dict[str, Any],
    migration_store: Any,
    relational_store: Any,
    actor: str,
) -> dict[str, Any]:
    """Materialize one reviewed LT longitudinal report as Context/Manual only."""
    if str(observation.get("feature_type") or "") != FEATURE_TYPE:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if str(observation.get("review_state") or "").strip().lower() != "approved":
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_owner_approval",
            "materialized": False,
        }

    value = (
        observation.get("value")
        if isinstance(observation.get("value"), dict)
        else {}
    )
    candidate = (
        value.get("longitudinal_report_candidate")
        if isinstance(value.get("longitudinal_report_candidate"), dict)
        else {}
    )
    if candidate.get("schema") != CANDIDATE_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if candidate.get("status") != "candidate_ready":
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_longitudinal_report",
            "materialized": False,
        }

    source_tier = authoritative_source_tier(
        candidate.get("source_tier_assignment")
    )
    if source_tier != "tier2":
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_source_tier",
            "materialized": False,
            "reason": (
                "Learning Thor longitudinal reports must remain authoritative "
                "Tier-2 Context/Manual evidence"
            ),
        }

    metadata = (
        source.get("metadata")
        if isinstance(source.get("metadata"), dict)
        else {}
    )
    job_id = str(metadata.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = str(binding.get("relation_id") or "").strip()
    if not relation_id:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_project_binding",
            "materialized": False,
        }

    observation_id = str(observation.get("observation_id") or "").strip()
    artifact_id = str(source.get("source_ref") or "").strip()
    report_text = candidate.get("report_text")
    report_sha = str(candidate.get("report_text_sha256") or "").strip().lower()
    if (
        not observation_id
        or not artifact_id
        or not isinstance(report_text, str)
        or len(report_sha) != 64
    ):
        raise ValueError("longitudinal report lacks provenance identity")
    actual_sha = hashlib.sha256(report_text.encode("utf-8")).hexdigest()
    if actual_sha != report_sha:
        raise ValueError("longitudinal report text SHA-256 mismatch")

    context_key = (
        "learning_thor.longitudinal_report."
        + _slug(candidate.get("report_key"))
    )
    source_ref = (
        "lt-longitudinal-report:"
        + observation_id
        + ":"
        + report_sha[:16]
    )
    prior = _existing_context(
        relational_store,
        relation_id=relation_id,
        context_key=context_key,
        source_ref=source_ref,
    )
    if prior is not None:
        context_record = prior
        deduplicated = True
    else:
        context_value = {
            "schema": CANDIDATE_SCHEMA,
            "source_project": "Learning Thor",
            "source_contract": candidate.get("source_contract"),
            "source_date": candidate.get("source_date"),
            "report_label": candidate.get("report_label"),
            "report_text": report_text,
            "report_text_sha256": report_sha,
            "report_text_exact_within_section": bool(
                candidate.get("report_text_exact_within_section")
            ),
            "report_marker_basis": candidate.get("report_marker_basis"),
            "report_origin": "user_longitudinal_report",
            "source_observation_id": observation_id,
            "source_artifact_id": artifact_id,
            "source_tier": "tier2",
            "confidence_scope": (
                "approved source faithfully contains the report; "
                "not confidence that reported hidden state is true"
            ),
            "manual_prior_only": True,
            "direct_observation": False,
            "hidden_state_truth": False,
            "counterpart_state_mutation": False,
            "wall_state_mutation": False,
            "gate_state_mutation": False,
            "calibration_state_mutation": False,
            "may_independently_raise_r_or_s": False,
            "may_prove_romance": False,
            "may_prove_exclusivity": False,
            "may_prove_partner_choice": False,
            "may_prove_consent": False,
            "corroboration_required_for_stronger_claims": True,
        }
        context_record = relational_store.add_context(
            relation_id=relation_id,
            context_key=context_key,
            value=context_value,
            source_tier="tier2",
            confidence=1.0,
            source_kind="learning_thor_user_longitudinal_report",
            source_ref=source_ref,
            status="active",
            actor=str(actor or "owner-admin"),
        )
        deduplicated = False

    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_context_manual_prior",
        "materialized": True,
        "deduplicated": deduplicated,
        "relation_id": relation_id,
        "context_id": context_record.get("context_id"),
        "context_key": context_key,
        "source_tier": "tier2",
        "report_text_sha256": report_sha,
        "writes": {
            "context_manual_prior": True,
            "direct_observation": False,
            "relational_evidence_event": False,
            "action_observation": False,
            "wall_state": False,
            "gate_state": False,
            "calibration_state": False,
            "counterpart_hidden_state": False,
        },
    }
