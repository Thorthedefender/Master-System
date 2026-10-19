"""CAP-016 / CMD-017: read-only, source-bounded adversarial bias challenge.

A claim is an interpretation, not an event. Caller-tagged support/challenge
event IDs are *candidates*, not semantic endorsements or contradictory facts.
Native event/knowledge clocks and source-group overlap are inspected without
writing evidence, making decisions, or inferring hidden counterpart state.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any

SCHEMA = "MSC-BIAS-CHALLENGE-COMMAND-1.0"
CAPABILITY = "CAP-016"
AUDIT_UNIT = "LT-AUDIT-MIG-016"
COMMANDS = frozenset({
    "i'm biased", "i’m biased", "am i biased", "challenge my read",
    "challenge my interpretation",
})
MAX_EVENTS_PER_SIDE = 12
MAX_CLAIM_BYTES = 4096


def _id(value: Any, name: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value.strip() != value
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("CAP-016 requires bounded explicit " + name)
    return value


def _instant(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value or len(value) > 120:
        return None
    try:
        value = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(dt.timezone.utc)


def _event_ids(value: Any, label: str) -> list[str]:
    if (not isinstance(value, list) or len(value) > MAX_EVENTS_PER_SIDE):
        raise ValueError("CAP-016 requires bounded event list: " + label)
    items = [_id(item, label + " item") for item in value]
    if len(set(items)) != len(items):
        raise ValueError("CAP-016 duplicate IDs within " + label)
    return items


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")).hexdigest()


def execute_bias_challenge_command(
    *, command: str, relation_id: str, claim: str,
    support_event_ids: list[str], challenge_event_ids: list[str],
    knowledge_cutoff: str | None, store: Any,
) -> dict[str, Any]:
    if (not isinstance(command, str) or len(command) > 120
            or " ".join(command.strip().casefold().split()).rstrip(".!") not in COMMANDS):
        raise ValueError("unsupported CAP-016 bias-challenge command")
    relation_id = _id(relation_id, "relation_id")
    if (not isinstance(claim, str) or not claim.strip()
            or len(claim.encode("utf-8")) > MAX_CLAIM_BYTES):
        raise ValueError("CAP-016 nonblank bounded claim required")
    supports = _event_ids(support_event_ids, "support_event_ids")
    challenges = _event_ids(challenge_event_ids, "challenge_event_ids")
    if set(supports) & set(challenges):
        raise ValueError("CAP-016 same event cannot serve on both review sides")
    cutoff = _instant(knowledge_cutoff) if knowledge_cutoff is not None else None
    if knowledge_cutoff is not None and cutoff is None:
        raise ValueError("CAP-016 knowledge_cutoff must be timezone-aware")
    store.get_relation(relation_id)

    event_ids = supports + challenges
    rows: dict[str, dict[str, Any]] = {}
    if event_ids:
        markers = ",".join("?" for _ in event_ids)
        with store.connect() as con:
            native = con.execute(
                "SELECT event_id,relation_id,ingest_sequence,source_kind,source_ref,"
                "source_revision_id,evidence_unit_id,event_origin,source_tier,"
                "runtime_eligible,modality,event_time,available_to_engine_at,"
                "ingested_at,supersedes_event_id FROM evidence_events"
                " WHERE relation_id=? AND event_id IN (" + markers + ")",
                [relation_id,*event_ids],
            ).fetchall()
        rows = {x["event_id"]:dict(x) for x in native}
        if len(rows) != len(event_ids):
            # Do not reveal cross-relation event existence.
            raise ValueError("CAP-016 some event references are unavailable in relation scope")

    checked: dict[str, dict[str, Any]] = {}
    withheld: list[dict[str,str]] = []
    for event_id in event_ids:
        item = rows[event_id]
        clocks = [_instant(item[k]) for k in
                  ("event_time", "available_to_engine_at", "ingested_at")]
        if any(value is None for value in clocks):
            withheld.append({"event_id":event_id,"reason":"SOURCE_CLOCK_UNRESOLVED"})
            continue
        if cutoff is not None and (clocks[1] > cutoff or clocks[2] > cutoff):
            withheld.append({
                "event_id":event_id,
                "reason":"NOT_KNOWABLE_AT_REQUESTED_CUTOFF",
            })
            continue
        lineage = [item[k] for k in ("source_kind","source_ref","source_revision_id")]
        anchor = [*lineage,item["evidence_unit_id"]]
        checked[event_id] = {
            "event_id": event_id,
            "ingest_sequence": item["ingest_sequence"],
            "event_time": item["event_time"],
            "available_to_engine_at": item["available_to_engine_at"],
            "ingested_at": item["ingested_at"],
            "source_tier": item["source_tier"],
            "event_origin": item["event_origin"],
            "modality": item["modality"],
            "runtime_eligible": bool(item["runtime_eligible"]),
            "source_lineage_sha256": _digest(lineage),
            "event_source_anchor_sha256": _digest(anchor),
            "supersedes_event_id": item["supersedes_event_id"],
            "original_source_text_disclosed": False,
            "role_verified_by_content": False,
        }

    support_rows = [checked[e] for e in supports if e in checked]
    challenge_rows = [checked[e] for e in challenges if e in checked]
    distinct_lineages = {x["source_lineage_sha256"] for x in checked.values()}
    all_lineages = [x["source_lineage_sha256"] for x in checked.values()]
    reused_source_count = len(all_lineages) - len(distinct_lineages)
    overlapping_lineages = sorted(
        {x["source_lineage_sha256"] for x in support_rows}
        & {x["source_lineage_sha256"] for x in challenge_rows}
    )
    caveats = [
        "Event existence and metadata do not prove the caller's interpretation.",
        "Caller-nominated challenge candidates are not verified contradictions.",
        "No provided negative controls does not prove that no counterexamples exist.",
        "Multiple native event IDs may come from the same underlying source.",
        "Direct observation, manual report and imported chronology have different authority.",
        "Hidden motives, consent, escalation and future outcomes are not inferable here.",
    ]
    if withheld:
        caveats.append("Some nominated events were withheld for clock/cutoff reasons.")
    if overlapping_lineages:
        caveats.append("Support and challenge candidates share source lineage.")
    if reused_source_count:
        caveats.append("Repeat source lineages do not add independent evidentiary credit.")
    if cutoff is None:
        caveats.append("No as-known-at cutoff supplied; source chronology is not point-in-time locked.")
    return {
        "ok": True, "schema": SCHEMA,
        "source_capability": CAPABILITY, "audit_unit": AUDIT_UNIT,
        "command": command, "relation_id": relation_id,
        "status": "READ_ONLY_ADVERSARIAL_REVIEW_NO_SEMANTIC_VERDICT",
        "claim_under_review": claim,
        "claim_sha256": hashlib.sha256(claim.encode("utf-8")).hexdigest(),
        "fact_vs_interpretation": {
            "claim_class": "USER_PROPOSED_INTERPRETATION",
            "independently_observed_fact_verdict": None,
            "source_content_semantically_verified": False,
            "caller_assigned_roles_are_not_source_classification": True,
            "only_native_metadata_and_time_eligibility_checked": True,
        },
        "candidate_evidence": {
            "support": support_rows, "challenge": challenge_rows,
            "support_candidacy_verified": False,
            "contradiction_verified": False,
            "nominated_support_count": len(supports),
            "nominated_challenge_count": len(challenges),
            "eligible_support_count": len(support_rows),
            "eligible_challenge_count": len(challenge_rows),
            "withheld": withheld,
            "distinct_source_lineage_count": len(distinct_lineages),
            "repeated_source_lineage_count": reused_source_count,
            "overlapping_source_lineage_sha256": overlapping_lineages,
            "native_inventory_complete": False,
            "sampling_coverage_verified": False,
        },
        "knowledge_cutoff": knowledge_cutoff,
        "epistemic_rule": "AvailableToEngineAt_AND_IngestedAt_MUST_BE_AT_OR_BEFORE_CUTOFF",
        "challenge_directions": [
            {
                "direction":"OVERINTERPRETATION",
                "verdict":"NOT_DETERMINED",
                "question":"What is directly observed, and which alternative explanations fit the same source?",
                "asserts_counterpart_hidden_intent":False,
            },
            {
                "direction":"PERMANENT_NULL_BIAS",
                "verdict":"NOT_DETERMINED",
                "question":"Are repeated, separately grounded observations coherently informative despite local uncertainty?",
                "asserts_aggregate_evidence_present":False,
            },
            {
                "direction":"FALSIFICATION_AND_SAMPLING",
                "verdict":"NOT_DETERMINED",
                "question":"Which independent negative controls, counterexamples or missing regimes would change this read?",
                "asserts_absent_counterexamples":False,
            },
        ],
        "interpretation_accepted": False,
        "relationship_state_changed": False,
        "bias_diagnosed": False,
        "caveats": caveats,
        "source_project_parity_verified": False,
        "owner_acceptance_verified": False,
        "github_actions_started": False,
        "authority": {
            "read_only": True,
            "native_historian_search_executed": False,
            "creates_or_edits_source_evidence": False,
            "mutates_wall_eod_calibration_or_consent": False,
            "records_new_derived_decision": False,
            "predicts_counterpart_hidden_state": False,
            "absence_of_evidence_is_evidence_of_absence": False,
            "promotes_dashboard_or_user_assertion_to_evidence": False,
        },
    }
