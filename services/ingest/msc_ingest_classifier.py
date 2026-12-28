from __future__ import annotations

import json
import mimetypes
import re
from dataclasses import dataclass, asdict, replace
from pathlib import PurePosixPath
from typing import Any, Mapping, Optional


if __package__:
    from .msc_ingest_queue_metrics import classify_reason
    from .msc_ingest_source_safety import inspect_format, safe_relative
    from .msc_ingest_threshold_policy import ACTIVE_POLICY, apply_threshold
    from .msc_ingest_route_contract import builtin_destination, route_parts
else:
    from msc_ingest_queue_metrics import classify_reason
    from msc_ingest_source_safety import inspect_format, safe_relative
    from msc_ingest_threshold_policy import ACTIVE_POLICY, apply_threshold
    from msc_ingest_route_contract import builtin_destination, route_parts


_SCHEMA = "MSC-INGEST-CLASSIFICATION-1.1"
_LEGACY_SCHEMA = "MSC-INGEST-CLASSIFICATION-1.0"
_REASON_SCHEMA = "MSC-INGEST-REVIEW-REASON-1.6"
_LEGACY_REASON_SCHEMAS = ("MSC-INGEST-REVIEW-REASON-1.0", "MSC-INGEST-REVIEW-REASON-1.1", "MSC-INGEST-REVIEW-REASON-1.2", "MSC-INGEST-REVIEW-REASON-1.3", "MSC-INGEST-REVIEW-REASON-1.4", "MSC-INGEST-REVIEW-REASON-1.5")


def read_classification_receipt(metadata):
    """Read recorded versions without rewriting or silently upgrading old receipts."""
    if not isinstance(metadata, Mapping):
        return None
    receipt = metadata.get("classification_receipt")
    if not isinstance(receipt, Mapping):
        return None
    if receipt.get("schema") not in (_LEGACY_SCHEMA, _SCHEMA):
        return None
    return dict(receipt)


def classification_reason_fields(metadata, reason, disposition):
    receipt = read_classification_receipt(metadata)
    if receipt and receipt.get("schema") == _SCHEMA:
        code = receipt.get("reason_code")
        valid_codes = {"protected_calibration", "protected_native_domain", "protected_multimodal",
                       "unresolved_attribution", "explicit_review_request", "unclassified",
                       "other_or_legacy", "auto_stage", "unknown_format", "mime_signature_mismatch", "untrusted_manifest_route",
                       "routing_conflict", "below_auto_stage_threshold", "unsupported_destination", "neutral_staging_review", "content_analysis_failed"}
        if receipt.get("reason_schema") in (*_LEGACY_REASON_SCHEMAS, _REASON_SCHEMA) and isinstance(code, str) and code in valid_codes:
            return {"classification_schema": _SCHEMA, "reason_code": code,
                    "reason_schema": receipt["reason_schema"], "reason_code_source": "recorded_classification"}
    return {"classification_schema": receipt.get("schema") if receipt else None,
            "reason_code": classify_reason(reason, disposition),
            "reason_schema": _REASON_SCHEMA, "reason_code_source": "derived_current_row"}
_PERSON_SEGMENT = re.compile(r"^(?:person|people)[-_]?([a-z0-9][a-z0-9_-]{0,63})$", re.I)
_PERSON_FILENAME = re.compile(r"(?:^|[_-])person[_-]{1,2}([a-z0-9][a-z0-9_-]{0,63})(?:[_-]|$)", re.I)

_GROWTH_MARKERS = (
    "growth",
    "daily_growth",
    "daily-growth",
    "growth_tracker",
    "growth-tracker",
    "runtime_state",
    "runtime-state",
)
_CALIBRATION_MARKERS = (
    "calibration",
    "calibrat",
    "action_table",
    "action-table",
    "threshold",
)
_TIMELINE_MARKERS = (
    "timeline",
    "event_ledger",
    "event-ledger",
    "history",
    "checkpoint",
)
_KNOWLEDGE_MARKERS = (
    "knowledge",
    "memory",
    "notes",
    "profile",
)
_FINANCIAL_MARKERS = (
    "financial",
    "finance",
    "bank_statement",
    "bank-statement",
    "transaction",
    "transactions",
    "account_balance",
    "account-balance",
    "credit_card",
    "credit-card",
    "budget",
    "expense",
    "income",
    "invoice",
)
_MEDICAL_MARKERS = (
    "medical",
    "health_record",
    "health-record",
    "lab_result",
    "lab-result",
    "medication",
    "prescription",
    "diagnosis",
    "clinical",
)
_CALENDAR_MARKERS = (
    "calendar",
    "schedule",
    "appointment",
    "meeting",
    "deadline",
    "reminder",
)
_RELATIONAL_MARKERS = (
    "relational",
    "relationship",
    "dyad",
    "interaction_log",
    "interaction-log",
    "conversation_export",
    "conversation-export",
    "chat_export",
    "chat-export",
)


def _slug(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9._-]+", "-", value)
    value = re.sub(r"-{2,}", "-", value).strip("-._")
    return value[:64] or "unknown"


def _contains_any(text: str, markers: tuple[str, ...]) -> bool:
    return any(marker in text for marker in markers)


def observed_domains(lower, sample_lower, modality):
    """Return distinct observed technical domain markers in fixed precedence order."""
    markers = (
        ("calibration", _CALIBRATION_MARKERS, True),
        ("financial", _FINANCIAL_MARKERS, True),
        ("medical", _MEDICAL_MARKERS, True),
        ("calendar", _CALENDAR_MARKERS, True),
        ("relational", _RELATIONAL_MARKERS, True),
        ("growth", _GROWTH_MARKERS, True),
        ("timeline", _TIMELINE_MARKERS, False),
        ("knowledge", _KNOWLEDGE_MARKERS, False),
    )
    return (("multimodal",) if modality else ()) + tuple(
        domain for domain, terms, check_sample in markers
        if _contains_any(lower, terms) or (check_sample and _contains_any(sample_lower, terms))
    )


_PROTECTED_REASONS = {
    "calibration": "calibration candidates are never auto-promoted",
    "financial": "native domain intake is candidate-only and owner-reviewed",
    "medical": "native domain intake is candidate-only and owner-reviewed",
    "calendar": "native domain intake is candidate-only and owner-reviewed",
    "relational": "native domain intake is candidate-only and owner-reviewed",
    "multimodal": "multimodal semantic extraction and identity attribution remain review-gated",
}


def infer_person_ref(relative_path: str, hints: Optional[Mapping[str, Any]] = None) -> Optional[str]:
    hints = hints or {}
    explicit = hints.get("person_ref")
    if isinstance(explicit, str) and explicit.strip():
        return _slug(explicit)

    path = PurePosixPath(relative_path.replace("\\", "/"))
    parts = [p for p in path.parts if p not in (".", "..")]

    # Preferred path form: people/<person>/file or person/<person>/file
    for idx, part in enumerate(parts[:-1]):
        if part.lower() in {"people", "person", "persons"} and idx + 1 < len(parts):
            candidate = _slug(parts[idx + 1])
            if candidate not in {"unknown", "shared", "all"}:
                return candidate

    # Compact directory form: people-thor/file
    for part in parts[:-1]:
        match = _PERSON_SEGMENT.match(part)
        if match:
            return _slug(match.group(1))

    # Explicit filename form: person__thor__growth.json
    filename = parts[-1] if parts else relative_path
    match = _PERSON_FILENAME.search(filename)
    if match:
        return _slug(match.group(1))

    return None


@dataclass(frozen=True)
class Classification:
    schema: str
    artifact_type: str
    domain: str
    person_ref: Optional[str]
    confidence: float
    proposed_route: str
    disposition: str
    reason: str
    media_type: str
    threshold_policy_version: str = ACTIVE_POLICY.version
    auto_stage_min_score: float = ACTIVE_POLICY.auto_stage_min_score
    routing_status: str = "resolved"
    observed_domain_codes: tuple[str, ...] = ()
    explicit_route_hint_present: bool = False

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["observed_domain_codes"] = list(self.observed_domain_codes)
        return result

    def receipt(self) -> dict[str, Any]:
        # Original classification, independent of later owner decisions.
        return {**self.to_dict(), "reason_schema": _REASON_SCHEMA,
                "score_kind": "heuristic_not_calibrated_probability",
                "reason_code": "auto_stage" if self.disposition == "AUTO_STAGE"
                else classify_reason(self.reason, self.disposition)}


def classify_artifact(
    relative_path: str,
    *,
    hints: Optional[Mapping[str, Any]] = None,
    sample_text: str = "",
) -> Classification:
    """Classify one staged export artifact.

    Safety model:
    - Manifest hints may propose routes but cannot grant automatic approval.
    - Calibration is always review-required; ingest never promotes calibration.
    - Person-specific authoritative writes never happen here. This classifier only
      proposes a staging route.
    - Ambiguous person attribution fails closed to review.
    """
    hints = hints or {}
    normalized = relative_path.replace("\\", "/").strip("/")
    lower = normalized.lower()
    sample_lower = sample_text[:32768].lower()

    media_type = mimetypes.guess_type(normalized)[0] or "application/octet-stream"
    modality = (
        "image" if media_type.startswith("image/") else
        "audio" if media_type.startswith("audio/") else
        "video" if media_type.startswith("video/") else
        None
    )
    person_ref = infer_person_ref(normalized, hints)
    observed = observed_domains(lower, sample_lower, modality)

    explicit_domain = hints.get("domain")
    explicit_type = hints.get("artifact_type")
    explicit_route = hints.get("destination") or hints.get("proposed_route")

    if isinstance(explicit_domain, str) and explicit_domain.strip():
        domain = _slug(explicit_domain)
        confidence = 0.99
        reason = "explicit ingest manifest domain"
    elif modality:
        domain = "multimodal"
        confidence = 0.95
        reason = f"{modality} media type detected; semantic extraction requires multimodal processing"
    elif _contains_any(lower, _CALIBRATION_MARKERS) or _contains_any(sample_lower, _CALIBRATION_MARKERS):
        domain = "calibration"
        confidence = 0.88
        reason = "calibration marker"
    elif _contains_any(lower, _FINANCIAL_MARKERS) or _contains_any(sample_lower, _FINANCIAL_MARKERS):
        domain = "financial"
        confidence = 0.90
        reason = "financial marker"
    elif _contains_any(lower, _MEDICAL_MARKERS) or _contains_any(sample_lower, _MEDICAL_MARKERS):
        domain = "medical"
        confidence = 0.90
        reason = "medical marker"
    elif _contains_any(lower, _CALENDAR_MARKERS) or _contains_any(sample_lower, _CALENDAR_MARKERS):
        domain = "calendar"
        confidence = 0.86
        reason = "calendar marker"
    elif _contains_any(lower, _RELATIONAL_MARKERS) or _contains_any(sample_lower, _RELATIONAL_MARKERS):
        domain = "relational"
        confidence = 0.86
        reason = "relational marker"
    elif _contains_any(lower, _GROWTH_MARKERS) or _contains_any(sample_lower, _GROWTH_MARKERS):
        domain = "growth"
        confidence = 0.82
        reason = "growth/runtime marker"
    elif _contains_any(lower, _TIMELINE_MARKERS):
        domain = "timeline"
        confidence = 0.76
        reason = "timeline/event marker"
    elif _contains_any(lower, _KNOWLEDGE_MARKERS):
        domain = "knowledge"
        confidence = 0.70
        reason = "knowledge/profile marker"
    elif person_ref:
        domain = "person"
        confidence = 0.72
        reason = "explicit person path/filename marker"
    else:
        domain = "unclassified"
        confidence = 0.20
        reason = "no confident route marker"

    if isinstance(explicit_type, str) and explicit_type.strip():
        artifact_type = _slug(explicit_type)
    elif domain == "multimodal":
        artifact_type = f"{modality or 'media'}_media"
    elif domain == "calibration":
        artifact_type = "calibration_candidate"
    elif domain in {"financial", "medical", "calendar", "relational"}:
        artifact_type = f"{domain}_candidate"
    elif domain == "growth":
        artifact_type = "growth_data"
    elif domain == "timeline":
        artifact_type = "timeline_or_event_data"
    elif domain == "knowledge":
        artifact_type = "knowledge_artifact"
    elif domain == "person":
        artifact_type = "person_artifact"
    else:
        artifact_type = "unknown_artifact"

    if isinstance(explicit_route, str) and explicit_route.strip():
        route = "/".join(_slug(p) for p in explicit_route.replace("\\", "/").split("/") if p)
        confidence = max(confidence, 0.99)
        reason += "; explicit staging destination"
    elif domain == "calibration":
        route = "calibration/candidates"
    elif domain == "multimodal":
        route = f"multimodal/{person_ref or 'unassigned'}"
    elif domain in {"financial", "medical", "calendar", "relational"}:
        route = f"{domain}/candidates/{person_ref or 'unassigned'}"
    elif domain in {"growth", "timeline", "knowledge", "person"}:
        route = f"{domain}/{person_ref or 'unassigned'}"
    else:
        route = "review/unclassified"

    # Fail-closed routing decisions.
    if domain == "calibration":
        disposition = "REVIEW_REQUIRED"
        reason += "; calibration candidates are never auto-promoted"
    elif domain in {"financial", "medical", "calendar", "relational"}:
        disposition = "REVIEW_REQUIRED"
        reason += "; native domain intake is candidate-only and owner-reviewed"
    elif domain == "multimodal":
        disposition = "REVIEW_REQUIRED"
        reason += "; multimodal semantic extraction and identity attribution remain review-gated"
    elif domain in {"growth", "timeline", "knowledge", "person"} and not person_ref:
        related = hints.get("related_person_refs")
        project_scoped = hints.get("project_scoped") is True
        if domain in {"knowledge", "timeline"} and project_scoped and isinstance(related, list):
            disposition = "AUTO_STAGE"
            reason += "; declared project-scoped provenance supplies related-person context"
        else:
            disposition = "REVIEW_REQUIRED"
            reason += "; person attribution unresolved"
    elif domain == "unclassified":
        disposition = "QUARANTINE"
    else:
        disposition = "AUTO_STAGE"

    # Independently classify the observed source without route/identity hints.
    # Package structure and matching hashes are provenance, not authorization.
    routing_keys = {"domain", "artifact_type", "person_ref", "destination",
                    "proposed_route", "project_scoped", "related_person_refs",
                    "trusted_package_manifest"}
    if routing_keys.intersection(hints):
        baseline = classify_artifact(relative_path, sample_text=sample_text)
        if disposition == "AUTO_STAGE" and (
                baseline.disposition != "AUTO_STAGE"
                or (domain, artifact_type, person_ref, route) !=
                   (baseline.domain, baseline.artifact_type, baseline.person_ref, baseline.proposed_route)):
            disposition = "REVIEW_REQUIRED"
            reason += "; untrusted manifest routing requires owner review"
    # Preserve every independently detected protected gate, not just the first.
    for candidate in observed:
        if candidate in _PROTECTED_REASONS:
            if disposition != "QUARANTINE":
                disposition = "REVIEW_REQUIRED"
            gate_clause = _PROTECTED_REASONS[candidate]
            if gate_clause not in reason.split("; "):
                reason += "; " + gate_clause

    # Conflicting technical evidence must not silently select an import route.
    conflict = len(observed) > 1
    if isinstance(explicit_domain, str) and explicit_domain.strip() and observed:
        conflict = conflict or domain not in observed
    supplied_routes = [value for value in (hints.get("destination"), hints.get("proposed_route"))
                       if isinstance(value, str) and value.strip()]
    normalized_routes = {"/".join(_slug(part) for part in value.replace("\\", "/").split("/") if part)
                         for value in supplied_routes}
    conflict = conflict or len(normalized_routes) > 1
    known_domains = set(_PROTECTED_REASONS) | {"growth", "timeline", "knowledge", "person", "unclassified"}
    if supplied_routes and route.split("/", 1)[0] in known_domains:
        conflict = conflict or route.split("/", 1)[0] != domain
    path_person = infer_person_ref(normalized)
    if path_person and isinstance(hints.get("person_ref"), str) and path_person != person_ref:
        # Neither competing attribution is an authorized association.
        conflict = True
        person_ref = None
    routing_status = "unresolved_conflict" if conflict else (
        "unresolved_unclassified" if domain == "unclassified" else "resolved")
    if conflict:
        if disposition != "QUARANTINE":
            disposition = "REVIEW_REQUIRED"
        route = "review/routing-conflict"
        reason += "; conflicting routing evidence requires owner review"

    # Unknown or malformed declarations never fall back to a real import lane.
    unsupported = (
        any(not route_parts(value) or builtin_destination(value) is None for value in supplied_routes)
        or (isinstance(explicit_domain, str) and explicit_domain.strip()
            and domain not in known_domains | {"archive"})
    )
    if unsupported:
        if disposition != "QUARANTINE":
            disposition = "REVIEW_REQUIRED"
        if not conflict or any(not route_parts(value) for value in supplied_routes):
            route = "review/unsupported-destination"
            routing_status = "unresolved_unsupported_destination"
        reason += "; unsupported destination requires owner review"

    # Explicitly non-person-scoped archive proposals can be retained without
    # inventing an identity. This lane is review-only, never a delivery target.
    if (domain == "archive" and not observed and not conflict and not unsupported
            and not person_ref and not hints.get("related_person_refs")
            and not hints.get("trusted_package_manifest")
            and (not supplied_routes or builtin_destination(route) == "archive")):
        route = "review/neutral"
        disposition = "REVIEW_REQUIRED"
        routing_status = "neutral_unassigned"
        reason += "; neutral staging requires owner review"

    disposition, below_floor = apply_threshold(disposition, confidence)
    if below_floor:
        reason += "; classifier score below automatic staging threshold"

    # Explicit review is monotone, including project-scoped eligibility.
    # A quarantine must never be weakened to ordinary review.
    if hints.get("require_review") is True:
        if disposition == "AUTO_STAGE":
            disposition = "REVIEW_REQUIRED"
        reason += "; manifest requested review"

    return Classification(
        schema=_SCHEMA,
        artifact_type=artifact_type,
        domain=domain,
        person_ref=person_ref,
        confidence=round(float(confidence), 3),
        proposed_route=route,
        disposition=disposition,
        reason=reason,
        media_type=media_type,
        threshold_policy_version=ACTIVE_POLICY.version,
        auto_stage_min_score=ACTIVE_POLICY.auto_stage_min_score,
        routing_status=routing_status,
        observed_domain_codes=observed,
        explicit_route_hint_present=bool(supplied_routes),
    )


def apply_analysis_guard(classification: Classification, analysis):
    """A recorded decode/parser failure may only tighten automatic eligibility."""
    if (classification.disposition == "AUTO_STAGE" and
            analysis.get("status") in {"decode_failed", "parse_failed_profiled", "analysis_failed"}):
        return replace(classification, disposition="REVIEW_REQUIRED",
                       reason=classification.reason + "; content analysis failure requires owner review")
    return classification


def apply_format_guard(classification: Classification, relative_path: str, prefix: bytes):
    """Only tighten staging decisions; never infer a new route from a signature."""
    evidence = inspect_format(relative_path, classification.media_type, prefix)
    condition = evidence["condition"]
    if condition not in {"unknown_format", "signature_mismatch"}:
        return classification, evidence
    reason = ("unknown source format requires owner review" if condition == "unknown_format"
              else "MIME signature mismatch requires owner review")
    disposition = classification.disposition
    route = classification.proposed_route
    if disposition == "AUTO_STAGE":
        disposition = "REVIEW_REQUIRED"
        route = "review/format"
    return replace(classification, disposition=disposition, proposed_route=route,
                   reason=classification.reason + "; " + reason), evidence


MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_MANIFEST_ARTIFACTS = 50000

# Generic manifests cannot mint translated-package provenance, canonical links,
# duplicate credit, or other server-generated evidence fields.
_GENERIC_FIELDS = {
    "domain": 64, "artifact_type": 64, "person_ref": 64,
    "destination": 500, "proposed_route": 500, "source_project": 200,
    "artifact_class": 100, "source_tier": 100, "telemetry_kind": 100,
    "contextual_telemetry_kind": 100, "source_kind": 100, "content_origin": 100,
}
_GENERIC_BOOLS = {"require_review", "raw_source", "project_scoped"}
_GENERIC_ALLOWED = set(_GENERIC_FIELDS) | _GENERIC_BOOLS | {"related_person_refs"}


class ManifestValidationError(ValueError):
    """Safe diagnostic: field location and failure code, never raw source values."""
    def __init__(self, field, code):
        self.field = field
        self.code = code
        super().__init__(f"manifest {field}: {code}")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ManifestValidationError("json", "duplicate_key")
        result[key] = value
    return result


def _bad_constant(_):
    raise ManifestValidationError("json", "nonfinite_number")


def _validate_hints(value, location, *, artifact=False):
    if not isinstance(value, dict):
        raise ManifestValidationError(location, "expected_object")
    result = {}
    allowed = _GENERIC_ALLOWED | ({"path"} if artifact else set())
    if set(value) - allowed:
        raise ManifestValidationError(location, "unsupported_or_reserved_field")
    for key, maximum in _GENERIC_FIELDS.items():
        if key not in value:
            continue
        item = value[key]
        if not isinstance(item, str) or not item.strip() or len(item) > maximum:
            raise ManifestValidationError(f"{location}.{key}", "invalid_string")
        if key == "person_ref" and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", item):
            raise ManifestValidationError(f"{location}.{key}", "invalid_person_ref")
        result[key] = item
    for key in _GENERIC_BOOLS:
        if key in value:
            if type(value[key]) is not bool:
                raise ManifestValidationError(f"{location}.{key}", "expected_boolean")
            result[key] = value[key]
    if "related_person_refs" in value:
        refs = value["related_person_refs"]
        if not isinstance(refs, list) or len(refs) > 100 or any(
                not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", ref)
                for ref in refs):
            raise ManifestValidationError(f"{location}.related_person_refs", "invalid_reference_list")
        # Preserve the review requirement without treating declared people as verified.
        result["related_person_refs"] = []
        result["require_review"] = True
    if artifact:
        path = value.get("path")
        if not isinstance(path, str) or len(path) > 1000:
            raise ManifestValidationError(f"{location}.path", "invalid_path")
        try:
            result["path"] = safe_relative(path)
        except ValueError as exc:
            raise ManifestValidationError(f"{location}.path", "unsafe_path") from exc
    return result


def parse_manifest_bytes(data: bytes) -> dict[str, Any]:
    """Validate the entire generic manifest before staging any artifact."""
    if len(data) > MAX_MANIFEST_BYTES:
        raise ManifestValidationError("json", "size_limit")
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object,
                         parse_constant=_bad_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ManifestValidationError("json", "invalid_encoding_or_json") from exc
    if not isinstance(obj, dict):
        raise ManifestValidationError("root", "expected_object")
    if obj.get("schema") not in ("MSC-INGEST-MANIFEST-1.0", "msc-ingest-manifest-1.0"):
        raise ManifestValidationError("schema", "unsupported_schema")
    if set(obj) - {"schema", "source_project", "export_id", "person_ref", "defaults", "artifacts", "require_review"}:
        raise ManifestValidationError("root", "unsupported_or_reserved_field")
    for key in ("source_project", "export_id"):
        if key in obj and (not isinstance(obj[key], str) or not obj[key].strip() or len(obj[key]) > 200):
            raise ManifestValidationError(key, "invalid_string")
    root_hints = _validate_hints({key: obj[key] for key in ("person_ref", "require_review") if key in obj}, "root")
    defaults = _validate_hints(obj.get("defaults", {}), "defaults")
    artifacts = obj.get("artifacts", [])
    if not isinstance(artifacts, list) or len(artifacts) > MAX_MANIFEST_ARTIFACTS:
        raise ManifestValidationError("artifacts", "invalid_or_oversize_array")
    validated = []
    seen = set()
    for index, item in enumerate(artifacts):
        entry = _validate_hints(item, f"artifacts[{index}]", artifact=True)
        if entry["path"] in seen:
            raise ManifestValidationError(f"artifacts[{index}].path", "duplicate_path")
        seen.add(entry["path"])
        validated.append(entry)
    result = {key: obj[key] for key in ("schema", "source_project", "export_id") if key in obj}
    return {**result, **root_hints, "defaults": defaults, "artifacts": validated}
