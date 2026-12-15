"""Learning Thor preregistered prediction migration.

Only source entries with a frozen evidence cutoff plus explicit hit and miss
conditions may enter MSC's native naturalistic Prediction Register. Broad
forecasts, simulation output, incomplete hypotheses, or model envelopes remain
non-observational project/model artifacts.
"""
from __future__ import annotations

import datetime
import re
from typing import Any

from services.ingest.msc_source_tier import (
    require_no_stage_match_probability,
    require_no_personal_hypothesis_register_v2,
)


CANDIDATE_SCHEMA = "MSC-LT-PREDICTION-REGISTER-CANDIDATE-1.0"
MATERIALIZATION_SCHEMA = "MSC-LT-PREDICTION-MATERIALIZATION-1.0"


HYPOTHESIS_LIFECYCLE_ERROR = "MSC-HYPOTHESIS-LIFECYCLE-322"
_NONACTIVE_HYPOTHESIS_STATES = frozenset({
    "retired", "rescoped", "retired_rescoped", "retired_and_rescoped",
    "superseded", "withdrawn",
})


def require_active_hypothesis_candidate(row: Any) -> None:
    """Prevent replay of explicitly nonactive hypotheses as new predictions.

    A new scope requires a separately preregistered entry, not rewriting an
    original. Unknown lifecycle state is not inferred from free text.
    """
    if not isinstance(row, dict):
        return
    for key in ("status", "state", "state_label", "hypothesis_status", "lifecycle_status"):
        value = row.get(key)
        if isinstance(value, str):
            normalized = re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")
            if normalized in _NONACTIVE_HYPOTHESIS_STATES:
                raise ValueError(HYPOTHESIS_LIFECYCLE_ERROR + ": nonactive hypothesis cannot be re-registered")
    if row.get("retired") is True or row.get("superseded") is True or row.get("rescoped") is True:
        raise ValueError(HYPOTHESIS_LIFECYCLE_ERROR + ": nonactive hypothesis cannot be re-registered")


def _normalized_cutoff(raw: Any, *, relative_path: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.datetime.fromisoformat(normalized)
        if parsed.tzinfo is not None and parsed.utcoffset() is not None:
            return parsed.isoformat()
    except ValueError:
        pass
    date_match = re.search(r"(20\d{2}-\d{2}-\d{2})", str(relative_path or ""))
    clock = re.search(r"(?i)\b(\d{1,2}):(\d{2})\s*(CDT|CST)\b", text)
    if date_match is None or clock is None:
        return text
    hour, minute, zone = clock.groups()
    offset = "-05:00" if zone.upper() == "CDT" else "-06:00"
    return f"{date_match.group(1)}T{int(hour):02d}:{minute}:00{offset}"


def materialize_learning_thor_predictions(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    prediction_register: Any,
    actor: str,
) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    payload = (
        candidate.get("payload")
        if isinstance(candidate.get("payload"), dict)
        else {}
    )
    if payload.get("schema") != CANDIDATE_SCHEMA:
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if str(candidate.get("status") or "").strip().lower() != "approved":
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "waiting_owner_approval",
            "materialized": False,
        }
    parsed = (
        payload.get("prediction_register")
        if isinstance(payload.get("prediction_register"), dict)
        else {}
    )
    if (
        parsed.get("status") != "candidate_ready"
        or not bool(parsed.get("naturalistic_only"))
    ):
        raise ValueError(
            "Learning Thor prediction candidate is not a naturalistic preregistered source"
        )

    # Preflight the entire declared forecast basis before binding or writes.
    for row in (candidate, payload, parsed):
        require_no_stage_match_probability(provenance=row)
        require_no_personal_hypothesis_register_v2(provenance=row)
    for item in (parsed.get("predictions") or []):
        require_no_stage_match_probability(provenance=item)
        require_no_personal_hypothesis_register_v2(provenance=item)
        require_active_hypothesis_candidate(item)

    job_id = str(candidate.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = str(binding.get("relation_id") or "").strip()
    if not relation_id:
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "waiting_project_binding",
            "materialized": False,
            "job_id": job_id or None,
        }

    predictions = [
        item
        for item in (parsed.get("predictions") or [])
        if isinstance(item, dict)
    ]
    if not predictions:
        return {
            "ok": True,
            "schema": MATERIALIZATION_SCHEMA,
            "status": "no_complete_predictions",
            "materialized": False,
            "relation_id": relation_id,
        }

    created = []
    for item in predictions:
        code = str(item.get("code") or "").strip()
        prediction_text = str(
            item.get("prediction_text") or ""
        ).strip()
        evidence_cutoff = _normalized_cutoff(
            item.get("evidence_cutoff"),
            relative_path=str(candidate.get("relative_path") or ""),
        )
        hit_conditions = [
            value
            for value in (item.get("hit_conditions") or [])
            if str(value or "").strip()
        ]
        miss_conditions = [
            value
            for value in (item.get("miss_conditions") or [])
            if str(value or "").strip()
        ]
        if not all(
            (
                code,
                prediction_text,
                evidence_cutoff,
                hit_conditions,
                miss_conditions,
            )
        ):
            raise ValueError(
                f"prediction {code or '<unknown>'} lost required frozen fields"
            )
        registered = prediction_register.register(
            relation_id=relation_id,
            code=code,
            title=str(item.get("title") or code),
            prediction_text=prediction_text,
            evidence_cutoff=evidence_cutoff,
            hit_conditions=hit_conditions,
            miss_conditions=miss_conditions,
            basis_event_ids=[],
            observation_window=(
                str(item.get("observation_window") or "").strip()
                or None
            ),
            confidence=(
                float(item["confidence"])
                if item.get("confidence") is not None
                else 0.5  # Native preregistration's neutral default, not evidence.
            ),
            naturalistic_only=True,
            model_epoch="learning-thor-migration",
            source_ref=str(candidate.get("relative_path") or "").strip() or None,
            actor=str(actor or "owner-admin"),
        )
        created.append(
            {
                "code": code,
                "prediction_id": registered.get("prediction_id"),
                "forecast_id": registered.get("forecast_id"),
                "deduplicated": bool(registered.get("deduplicated")),
                "state": registered.get("state"),
            }
        )

    return {
        "ok": True,
        "schema": MATERIALIZATION_SCHEMA,
        "status": "materialized_predictions",
        "materialized": True,
        "relation_id": relation_id,
        "artifact_id": candidate.get("artifact_id"),
        "prediction_count": len(created),
        "predictions": created,
        "incomplete_source_entries_ignored": int(
            parsed.get("incomplete_prediction_count") or 0
        ),
        "writes": {
            "prediction_register": True,
            "relational_evidence": False,
            "wall_state": False,
            "gate_state": False,
            "consent_state": False,
        },
        "laws": {
            "naturalistic_only": True,
            "manufactured_behavior_allowed": False,
            "prediction_output_moves_formal_state": False,
            "model_output_is_observation": False,
        },
    }
