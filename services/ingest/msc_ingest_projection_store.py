"""Native MSC ingest projection ledger.

This store records where an ingest artifact has actually been projected inside
Master-owned services. It is deliberately separate from external HTTP delivery:
native evidence/provenance registration must not depend on an optional adapter.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect


SCHEMA = "MSC-INGEST-NATIVE-PROJECTION-1.0"
PROVENANCE_GRAPH_SCHEMA = "MSC-PROVENANCE-LINEAGE-GRAPH-1.0"
COVERAGE_VECTOR_SCHEMA = "MSC-EVIDENCE-COVERAGE-VECTOR-1.0"
_LEARNING_THOR_SYSTEM_ARTIFACT_CLASSES = {
    "DECODER",
    "PROTOCOL_OR_ARCHITECTURE",
    "PROJECT_CONTROL_LIST",
}
_LEARNING_THOR_DEFINITION_OR_OUTPUT_CLASSES = {
    "CALIBRATION",
    "MODEL_OR_PROJECT_ARTIFACT",
    "SIMULATION_OR_SANDBOX",
    "FORECAST_OR_PREDICTION",
}
_LEARNING_THOR_RUNTIME_DEFINITION_CLASSES = {
    "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
    "PERSONAL_GROWTH_RUNTIME",
}
_LEARNING_THOR_RUNTIME_DEFINITION_MARKERS = (
    "/config/",
    "/manifests/",
    "/schemas/",
    "contract",
    "architecture",
    "handoff",
    "feature_registry",
    "execution_plan",
    "boot_manifest",
    "subengine_config",
    "dashboard_schema",
)
_LEARNING_THOR_RUNTIME_TELEMETRY_MARKERS = (
    "/daily/",
    "/logs/",
    "/state/",
    "/eod/",
    "current_day_event_register",
    "daily_state",
    "persistence_journal",
    "health_and_errors",
    "final_run_receipt",
)

_SYSTEM_HINTS = {
    "engine", "generator", "config", "configuration", "build", "runtime",
    "model", "prompt", "schema", "pipeline", "workflow", "decoder",
    "decrypt", "processor", "agent",
}
_CONFIG_EXTENSIONS = {
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
    ".py", ".js", ".ts", ".java", ".kt", ".gradle", ".properties",
}


def _stable_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _learning_thor_system_candidate(
    job: dict[str, Any],
    artifact: dict[str, Any],
    package: dict[str, Any],
    content_analysis: dict[str, Any],
) -> bool:
    if str(job.get("source_project") or "").strip().lower() != "learning thor":
        return False
    if not bool(package.get("trusted_package_manifest")):
        return False
    artifact_class = str(package.get("artifact_class") or "").strip().upper()
    if artifact_class in _LEARNING_THOR_SYSTEM_ARTIFACT_CLASSES:
        return True
    path = str(artifact.get("relative_path") or "").replace("\\", "/").lower()
    if artifact_class in _LEARNING_THOR_DEFINITION_OR_OUTPUT_CLASSES:
        if artifact_class == "FORECAST_OR_PREDICTION":
            return False
        return any(
            token in path
            for token in (
                "protocol",
                "architecture",
                "schema",
                "config",
                "engine",
                "simulator",
                "decoder",
                "registry",
            )
        )
    if artifact_class not in _LEARNING_THOR_RUNTIME_DEFINITION_CLASSES:
        return False
    path = str(artifact.get("relative_path") or "").replace("\\", "/").lower()
    if any(token in path for token in _LEARNING_THOR_RUNTIME_TELEMETRY_MARKERS):
        return False
    return (
        any(
            token in path
            for token in _LEARNING_THOR_RUNTIME_DEFINITION_MARKERS
        )
        or bool(content_analysis.get("system_definition_candidate"))
    )


def _system_candidate(relative_path: str, artifact_type: str, domain: str) -> bool:
    path = str(relative_path or "").lower()
    name = Path(path).name
    suffix = Path(name).suffix.lower()
    haystack = " ".join([path, str(artifact_type or "").lower(), str(domain or "").lower()])
    return suffix in _CONFIG_EXTENSIONS and any(token in haystack for token in _SYSTEM_HINTS)


class IngestProjectionStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self):
        return durable_connect(self.db_path)

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS ingest_evidence (
                    artifact_id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    source_project TEXT,
                    relative_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    media_type TEXT,
                    people_json TEXT NOT NULL,
                    source_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS ingest_projections (
                    artifact_id TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    status TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(artifact_id, destination)
                );

                CREATE TABLE IF NOT EXISTS ingest_system_candidates (
                    artifact_id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    source_project TEXT,
                    relative_path TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    analysis_status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE INDEX IF NOT EXISTS idx_ingest_projection_destination
                ON ingest_projections(destination, status, updated_at DESC);

                CREATE INDEX IF NOT EXISTS idx_ingest_evidence_project
                ON ingest_evidence(source_project, updated_at DESC);
                """
            )

    @staticmethod
    def _loads(raw: str, default: Any) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return default

    def _fingerprint(self, job: dict[str, Any], artifact: dict[str, Any]) -> str:
        return _stable_hash(
            {
                "job_id": job.get("id") or artifact.get("job_id"),
                "source_project": job.get("source_project"),
                "artifact_id": artifact.get("id"),
                "sha256": artifact.get("sha256"),
                "domain": artifact.get("domain"),
                "artifact_type": artifact.get("artifact_type"),
                "people": artifact.get("people") or [],
                "related_person_refs": artifact.get("related_person_refs") or [],
                "metadata": artifact.get("metadata") or {},
                "status": artifact.get("status"),
                "disposition": artifact.get("disposition"),
            }
        )

    def record_projection(
        self,
        artifact_id: str,
        destination: str,
        status: str,
        *,
        fingerprint: str,
        detail: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        artifact_id = str(artifact_id or "").strip()
        destination = str(destination or "").strip().lower()
        status = str(status or "").strip().lower()
        if not artifact_id or not destination or not status:
            raise ValueError("artifact_id, destination, and status are required")
        detail = detail or {}
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO ingest_projections(
                    artifact_id,destination,status,fingerprint,detail_json
                ) VALUES(?,?,?,?,?)
                ON CONFLICT(artifact_id,destination) DO UPDATE SET
                    status=excluded.status,
                    fingerprint=excluded.fingerprint,
                    detail_json=excluded.detail_json,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    artifact_id,
                    destination,
                    status,
                    fingerprint,
                    json.dumps(detail, sort_keys=True, default=str),
                ),
            )
            row = c.execute(
                "SELECT * FROM ingest_projections WHERE artifact_id=? AND destination=?",
                (artifact_id, destination),
            ).fetchone()
        item = dict(row)
        item["detail"] = self._loads(item.pop("detail_json"), {})
        return item


    @staticmethod
    def _coverage_dimension(
        *,
        observed: int = 0,
        unknown: int = 0,
        unsampled: int = 0,
        censored: int = 0,
        basis: str,
    ) -> dict[str, Any]:
        observed = max(0, int(observed))
        unknown = max(0, int(unknown))
        unsampled = max(0, int(unsampled))
        censored = max(0, int(censored))
        total = observed + unknown + unsampled + censored
        if total == 0 or unsampled == total:
            state = "unsampled"
        elif observed == total:
            state = "observed"
        elif censored == total:
            state = "censored"
        elif unknown == total:
            state = "unknown"
        else:
            state = "partial"
        return {
            "state": state,
            "sample_count": total,
            "observed_count": observed,
            "unknown_count": unknown,
            "unsampled_count": unsampled,
            "censored_count": censored,
            "basis": str(basis or ""),
            "absence_is_negative_evidence": False,
        }

    def evidence_coverage_vector(self, artifact_id: str) -> dict[str, Any]:
        """Return Evidence Engine observability coverage for one source artifact.

        This is deliberately distinct from projection-completion coverage. It
        records which fields were actually sampled/observable in source-backed
        windows and preserves unknown, unsampled, and censored states as
        non-negative evidence.
        """
        artifact_id = str(artifact_id or "").strip()
        if not artifact_id:
            raise ValueError("artifact_id is required")

        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM ingest_evidence WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": COVERAGE_VECTOR_SCHEMA,
                "artifact_id": artifact_id,
                "status": "missing_evidence_registration",
                "sample_windows": [],
                "dimensions": {},
                "unknown_dimensions": [],
                "coverage_percentage": None,
                "coverage_percentage_reason": (
                    "No evidence registration exists; a sampling denominator "
                    "cannot be invented."
                ),
                "policy": {
                    "authority": "evidence_engine",
                    "missing_is_not_negative_evidence": True,
                    "unsampled_is_not_inactivity": True,
                    "censored_is_not_negative_evidence": True,
                    "derived_engines_may_rewrite": False,
                },
            }

        evidence = dict(row)
        metadata = self._loads(evidence.get("metadata_json") or "{}", {})
        if not isinstance(metadata, dict):
            metadata = {}
        package = (
            metadata.get("package")
            if isinstance(metadata.get("package"), dict)
            else {}
        )
        source_identity = (
            metadata.get("source_identity")
            if isinstance(metadata.get("source_identity"), dict)
            else {}
        )
        source_tier = (
            metadata.get("source_tier_assignment")
            if isinstance(metadata.get("source_tier_assignment"), dict)
            else {}
        )
        sections = (
            package.get("canonical_interaction_decode")
            if isinstance(package.get("canonical_interaction_decode"), list)
            else []
        )

        sample_windows: list[dict[str, Any]] = []
        samples: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for section_index, raw_section in enumerate(sections, start=1):
            if not isinstance(raw_section, dict):
                continue
            messages = (
                raw_section.get("messages")
                if isinstance(raw_section.get("messages"), list)
                else []
            )
            clean_messages = [
                message for message in messages if isinstance(message, dict)
            ]
            event_times = sorted(
                str(message.get("event_time") or "").strip()
                for message in clean_messages
                if str(message.get("event_time") or "").strip()
            )
            group_id = str(raw_section.get("group_id") or "").strip()
            section_sha = str(
                raw_section.get("section_sha256") or ""
            ).strip()
            window_id = (
                "lt-window:" + group_id
                if group_id
                else (
                    "lt-window:sha256:" + section_sha
                    if section_sha
                    else f"artifact-window:{artifact_id}:{section_index}"
                )
            )
            sample_windows.append(
                {
                    "window_id": window_id,
                    "sampling_basis": "package_canonical_reference_text",
                    "event_date": raw_section.get("event_date"),
                    "event_time_start": event_times[0] if event_times else None,
                    "event_time_end": event_times[-1] if event_times else None,
                    "source_timezone": raw_section.get("source_timezone"),
                    "channel": raw_section.get("channel"),
                    "sample_count": len(clean_messages),
                    "sample_state": (
                        "observed" if clean_messages else "unsampled"
                    ),
                    "group_id": group_id or None,
                    "reference_path": raw_section.get("reference_path"),
                }
            )
            for message in clean_messages:
                samples.append((raw_section, message))

        if not sample_windows:
            sample_windows.append(
                {
                    "window_id": "artifact-window:" + artifact_id,
                    "sampling_basis": "artifact_source_only",
                    "event_date": package.get("event_date_from_path") or None,
                    "event_time_start": None,
                    "event_time_end": None,
                    "source_timezone": None,
                    "channel": None,
                    "sample_count": 0,
                    "sample_state": "unsampled",
                    "group_id": None,
                    "reference_path": None,
                }
            )

        sample_count = len(samples)
        if sample_count:
            text_observed = sum(
                1
                for _, message in samples
                if str(message.get("text") or "").strip()
            )
            time_observed = sum(
                1
                for _, message in samples
                if str(message.get("event_time") or "").strip()
            )
            channel_observed = sum(
                1
                for section, _ in samples
                if str(section.get("channel") or "").strip()
            )
            speaker_observed = sum(
                1
                for _, message in samples
                if str(message.get("speaker_label") or "").strip()
            )
            timezone_observed = sum(
                1
                for section, message in samples
                if str(
                    message.get("source_timezone")
                    or section.get("source_timezone")
                    or ""
                ).strip()
            )
            reply_target_observed = sum(
                1
                for _, message in samples
                if str(message.get("target_label") or "").strip()
            )

            dimensions = {
                "source_material": self._coverage_dimension(
                    observed=1,
                    basis="registered immutable source artifact",
                ),
                "canonical_message_text": self._coverage_dimension(
                    observed=text_observed,
                    unknown=sample_count - text_observed,
                    basis="exact source-visible canonical reference text",
                ),
                "event_time": self._coverage_dimension(
                    observed=time_observed,
                    unknown=sample_count - time_observed,
                    basis="source-visible canonical message timestamp",
                ),
                "channel": self._coverage_dimension(
                    observed=channel_observed,
                    unknown=sample_count - channel_observed,
                    basis="canonical interaction section channel",
                ),
                "speaker": self._coverage_dimension(
                    observed=speaker_observed,
                    unknown=sample_count - speaker_observed,
                    basis="source-visible canonical speaker label",
                ),
                "source_timezone": self._coverage_dimension(
                    observed=timezone_observed,
                    unknown=sample_count - timezone_observed,
                    basis="canonical reference source timezone",
                ),
                "reply_target": self._coverage_dimension(
                    observed=reply_target_observed,
                    unknown=sample_count - reply_target_observed,
                    basis=(
                        "explicit formal reply target only; adjacency does not "
                        "resolve target"
                    ),
                ),
            }
        else:
            dimensions = {
                "source_material": self._coverage_dimension(
                    observed=1,
                    basis="registered source artifact",
                ),
                "canonical_message_text": self._coverage_dimension(
                    unsampled=1,
                    basis="no canonical message sample window",
                ),
                "event_time": self._coverage_dimension(
                    unsampled=1,
                    basis="no canonical message sample window",
                ),
                "channel": self._coverage_dimension(
                    unsampled=1,
                    basis="no canonical message sample window",
                ),
                "speaker": self._coverage_dimension(
                    unsampled=1,
                    basis="no canonical message sample window",
                ),
                "source_timezone": self._coverage_dimension(
                    unsampled=1,
                    basis="no canonical message sample window",
                ),
                "reply_target": self._coverage_dimension(
                    unsampled=1,
                    basis="no canonical message sample window",
                ),
            }

        semantic_states = [
            item["state"]
            for key, item in dimensions.items()
            if key != "source_material"
        ]
        if not sample_count:
            status = "unsampled"
        elif all(state == "observed" for state in semantic_states):
            status = "observed"
        else:
            status = "partial"

        unknown_dimensions = sorted(
            key
            for key, item in dimensions.items()
            if item["state"] in {"partial", "unknown", "unsampled", "censored"}
        )
        return {
            "ok": True,
            "schema": COVERAGE_VECTOR_SCHEMA,
            "artifact_id": artifact_id,
            "status": status,
            "authority": "evidence_engine",
            "source": {
                "source_project": evidence.get("source_project"),
                "relative_path": evidence.get("relative_path"),
                "content_identity": source_identity.get("content_identity"),
                "occurrence_identity": source_identity.get("occurrence_identity"),
                "source_tier": source_tier.get("normalized_tier"),
            },
            "sample_windows": sample_windows,
            "declared_sample_count": sample_count,
            "dimensions": dimensions,
            "unknown_dimensions": unknown_dimensions,
            "coverage_percentage": None,
            "coverage_percentage_reason": (
                "The source-project contract does not provide a complete real-world "
                "sampling denominator; MSC reports explicit sampled/unknown states "
                "instead of inventing a completeness percentage."
            ),
            "policy": {
                "authority": "evidence_engine",
                "missing_is_not_negative_evidence": True,
                "unknown_is_not_negative_evidence": True,
                "unsampled_is_not_inactivity": True,
                "censored_is_not_negative_evidence": True,
                "adjacency_does_not_resolve_reply_target": True,
                "derived_engines_may_rewrite": False,
                "pipeline_completion_coverage_is_separate": True,
            },
        }

    def register_evidence(self, job: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
        artifact_id = str(artifact.get("id") or "").strip()
        if not artifact_id:
            raise ValueError("artifact id is required")
        people = artifact.get("people") if isinstance(artifact.get("people"), list) else []
        related = artifact.get("related_person_refs")
        if not isinstance(related, list):
            metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
            related = metadata.get("related_person_refs") if isinstance(metadata.get("related_person_refs"), list) else []
        source = {
            "name": job.get("source_name"),
            "sha256": job.get("source_sha256"),
            "project": job.get("source_project"),
        }
        metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
        fingerprint = self._fingerprint(job, artifact)
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO ingest_evidence(
                    artifact_id,job_id,source_project,relative_path,sha256,
                    domain,artifact_type,media_type,people_json,source_json,
                    metadata_json,fingerprint
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(artifact_id) DO UPDATE SET
                    job_id=excluded.job_id,
                    source_project=excluded.source_project,
                    relative_path=excluded.relative_path,
                    sha256=excluded.sha256,
                    domain=excluded.domain,
                    artifact_type=excluded.artifact_type,
                    media_type=excluded.media_type,
                    people_json=excluded.people_json,
                    source_json=excluded.source_json,
                    metadata_json=excluded.metadata_json,
                    fingerprint=excluded.fingerprint,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    artifact_id,
                    str(job.get("id") or artifact.get("job_id") or ""),
                    job.get("source_project"),
                    str(artifact.get("relative_path") or ""),
                    str(artifact.get("sha256") or ""),
                    str(artifact.get("domain") or "unknown"),
                    str(artifact.get("artifact_type") or "unknown"),
                    artifact.get("media_type"),
                    json.dumps({"people": people, "related_person_refs": related}, sort_keys=True),
                    json.dumps(source, sort_keys=True),
                    json.dumps(metadata, sort_keys=True, default=str),
                    fingerprint,
                ),
            )
        self.record_projection(
            artifact_id,
            "evidence",
            "stored",
            fingerprint=fingerprint,
            detail={
                "sha256": artifact.get("sha256"),
                "source_project": job.get("source_project"),
                "raw_bytes_owner": "ingest",
            },
        )
        coverage_vector = self.evidence_coverage_vector(artifact_id)
        self.record_projection(
            artifact_id,
            "evidence_coverage",
            str(coverage_vector.get("status") or "unknown"),
            fingerprint=fingerprint,
            detail=coverage_vector,
        )
        source_tier_assignment = (
            metadata.get("source_tier_assignment")
            if isinstance(metadata.get("source_tier_assignment"), dict)
            else {}
        )
        if source_tier_assignment:
            normalized_tier = str(
                source_tier_assignment.get("normalized_tier") or ""
            ).strip().lower()
            status = str(
                source_tier_assignment.get("status") or "unresolved"
            ).strip().lower()
            self.record_projection(
                artifact_id,
                "source_tier",
                (
                    "assigned_" + normalized_tier
                    if normalized_tier in {"tier1", "tier2", "tier3"}
                    else "unresolved"
                ),
                fingerprint=fingerprint,
                detail={
                    **source_tier_assignment,
                    "assignment_status": status,
                    "downstream_reinterpretation_allowed": False,
                },
            )
        return self.artifact_state(artifact_id)

    def register_context_projections(self, job: dict[str, Any], artifact: dict[str, Any]) -> None:
        artifact_id = str(artifact.get("id") or "").strip()
        if not artifact_id:
            return
        fingerprint = self._fingerprint(job, artifact)
        people = artifact.get("people") if isinstance(artifact.get("people"), list) else []
        related = artifact.get("related_person_refs") if isinstance(artifact.get("related_person_refs"), list) else []
        person_refs = sorted({
            str(item.get("person_ref") or "").strip()
            for item in people
            if isinstance(item, dict) and str(item.get("person_ref") or "").strip()
        } | {
            str(value or "").strip() for value in related if str(value or "").strip()
        })
        mentions = (
            artifact.get("identity_mentions")
            if isinstance(artifact.get("identity_mentions"), list)
            else []
        )
        resolved_person_ids = sorted({
            str(item.get("resolved_person_id") or "").strip()
            for item in mentions
            if isinstance(item, dict)
            and str(item.get("status") or "") == "resolved"
            and str(item.get("resolved_person_id") or "").strip()
        })
        unresolved_mentions = [
            item
            for item in mentions
            if isinstance(item, dict)
            and str(item.get("status") or "") == "unresolved"
        ]
        rejected_mentions = [
            item
            for item in mentions
            if isinstance(item, dict)
            and str(item.get("status") or "") == "rejected"
        ]
        if resolved_person_ids and unresolved_mentions:
            identity_status = "linked_with_unresolved_mentions"
        elif resolved_person_ids:
            identity_status = "linked"
        elif unresolved_mentions:
            identity_status = "needs_identity_review"
        elif mentions and rejected_mentions:
            identity_status = "mentions_rejected"
        elif person_refs and not mentions:
            # Legacy/manual rows may predate first-class mention registration.
            # Raw references never count as canonical links once mentions exist.
            identity_status = "raw_reference_only"
        else:
            identity_status = "unassigned"
        self.record_projection(
            artifact_id,
            "identity_context",
            identity_status,
            fingerprint=fingerprint,
            detail={
                "person_refs": person_refs,
                "resolved_person_ids": resolved_person_ids,
                "unresolved_mentions": [
                    {
                        "mention_id": item.get("mention_id"),
                        "raw_text": item.get("raw_text"),
                        "relationship_role": item.get("relationship_role"),
                    }
                    for item in unresolved_mentions
                ],
                "rejected_mentions": [
                    {
                        "mention_id": item.get("mention_id"),
                        "raw_text": item.get("raw_text"),
                        "relationship_role": item.get("relationship_role"),
                    }
                    for item in rejected_mentions
                ],
                "relationships": people,
                "mentions": mentions,
            },
        )

        project = str(job.get("source_project") or "").strip()
        if project:
            self.record_projection(
                artifact_id,
                "project_context",
                "linked",
                fingerprint=fingerprint,
                detail={"project": project},
            )
        else:
            self.record_projection(
                artifact_id,
                "project_context",
                "unassigned",
                fingerprint=fingerprint,
                detail={},
            )

        metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
        content_analysis = (
            metadata.get("content_analysis")
            if isinstance(metadata.get("content_analysis"), dict)
            else {}
        )
        package = (
            metadata.get("package")
            if isinstance(metadata.get("package"), dict)
            else {}
        )
        learning_thor_system_candidate = _learning_thor_system_candidate(
            job,
            artifact,
            package,
            content_analysis,
        )
        system_candidate = (
            bool(content_analysis.get("system_definition_candidate"))
            or learning_thor_system_candidate
            or _system_candidate(
                str(artifact.get("relative_path") or ""),
                str(artifact.get("artifact_type") or ""),
                str(artifact.get("domain") or ""),
            )
        )
        if system_candidate:
            analysis_status = str(content_analysis.get("status") or "pending_content_analysis")
            if analysis_status in {"parsed", "parsed_sample", "structure_profiled", "profiled"}:
                registry_status = "candidate_ready_for_owner_review"
            elif analysis_status in {"parse_failed_profiled", "analysis_failed"}:
                registry_status = "analysis_failed"
            else:
                registry_status = "pending_content_analysis"
            with self.connect() as c:
                c.execute(
                    """
                    INSERT INTO ingest_system_candidates(
                        artifact_id,job_id,source_project,relative_path,
                        artifact_type,domain,analysis_status,metadata_json
                    ) VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(artifact_id) DO UPDATE SET
                        job_id=excluded.job_id,
                        source_project=excluded.source_project,
                        relative_path=excluded.relative_path,
                        artifact_type=excluded.artifact_type,
                        domain=excluded.domain,
                        analysis_status=excluded.analysis_status,
                        metadata_json=excluded.metadata_json,
                        updated_at=CURRENT_TIMESTAMP
                    """,
                    (
                        artifact_id,
                        str(job.get("id") or artifact.get("job_id") or ""),
                        job.get("source_project"),
                        str(artifact.get("relative_path") or ""),
                        str(artifact.get("artifact_type") or ""),
                        str(artifact.get("domain") or ""),
                        registry_status,
                        json.dumps(metadata, sort_keys=True, default=str),
                    ),
                )
            self.record_projection(
                artifact_id,
                "system_registry",
                registry_status,
                fingerprint=fingerprint,
                detail={
                    "reason": (
                        "trusted Learning Thor system/runtime artifact class"
                        if learning_thor_system_candidate
                        else "engine/config/build-like artifact detected"
                    ),
                    "artifact_class": package.get("artifact_class"),
                    "trusted_learning_thor_system_candidate": bool(
                        learning_thor_system_candidate
                    ),
                    "content_analysis_status": analysis_status,
                    "content_analysis_completed": registry_status == "candidate_ready_for_owner_review",
                    "parser": content_analysis.get("parser"),
                    "system_signals": content_analysis.get("system_signals") or [],
                    "owner_review_required": True,
                },
            )

    def mark_learning(
        self,
        job: dict[str, Any],
        artifact: dict[str, Any],
        *,
        status: str,
        detail: dict[str, Any] | None = None,
    ) -> None:
        self.record_projection(
            str(artifact.get("id") or ""),
            "learning",
            status,
            fingerprint=self._fingerprint(job, artifact),
            detail=detail or {},
        )


    def provenance_lineage(self, artifact_id: str) -> dict[str, Any]:
        """Return a bounded read-model graph over authoritative source lineage.

        The graph is reconstructed from durable native evidence/projection state.
        It never mutates source identity, duplicate credit, tier authority, or raw
        archive facts, and it never invents missing lineage components.
        """
        artifact_id = str(artifact_id or "").strip()
        if not artifact_id:
            raise ValueError("artifact_id is required")

        with self.connect() as c:
            evidence_row = c.execute(
                "SELECT * FROM ingest_evidence WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
            projection_rows = c.execute(
                """
                SELECT * FROM ingest_projections
                WHERE artifact_id=? ORDER BY destination
                """,
                (artifact_id,),
            ).fetchall()

        if evidence_row is None:
            return {
                "ok": False,
                "schema": PROVENANCE_GRAPH_SCHEMA,
                "artifact_id": artifact_id,
                "lineage_complete": False,
                "nodes": [],
                "edges": [],
                "summary": {"nodes": 0, "edges": 0, "by_kind": {}},
                "uncertainty": {
                    "status": "missing_evidence_registration",
                    "missing_authoritative_components": ["ingest_evidence"],
                    "inferred_components": [],
                    "unknowns_preserved": True,
                },
                "policy": {
                    "source_fact_authority": "evidence_engine",
                    "derived_engines_may_rewrite_source_facts": False,
                    "graph_is_read_model": True,
                    "raw_source_bytes_embedded": False,
                    "missing_components_are_inferred": False,
                },
            }

        evidence = dict(evidence_row)
        metadata = self._loads(evidence.get("metadata_json") or "{}", {})
        if not isinstance(metadata, dict):
            metadata = {}
        source = self._loads(evidence.get("source_json") or "{}", {})
        if not isinstance(source, dict):
            source = {}
        source_identity = (
            metadata.get("source_identity")
            if isinstance(metadata.get("source_identity"), dict)
            else {}
        )
        archive = (
            metadata.get("raw_source_archive")
            if isinstance(metadata.get("raw_source_archive"), dict)
            else {}
        )
        governor = (
            metadata.get("evidence_governor")
            if isinstance(metadata.get("evidence_governor"), dict)
            else {}
        )
        source_tier = (
            metadata.get("source_tier_assignment")
            if isinstance(metadata.get("source_tier_assignment"), dict)
            else {}
        )

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        node_ids: set[str] = set()
        edge_ids: set[str] = set()

        def add_node(
            node_id: str,
            kind: str,
            title: str,
            status: str = "",
            **detail: Any,
        ) -> str:
            node_id = str(node_id or "").strip()
            if not node_id:
                return ""
            if node_id not in node_ids:
                node_ids.add(node_id)
                nodes.append(
                    {
                        "id": node_id,
                        "kind": kind,
                        "title": str(title or node_id),
                        "status": str(status or ""),
                        "detail": detail,
                    }
                )
            return node_id

        def add_edge(source_id: str, target_id: str, kind: str, **detail: Any) -> None:
            source_id = str(source_id or "").strip()
            target_id = str(target_id or "").strip()
            if not source_id or not target_id:
                return
            edge_id = f"{source_id}->{target_id}:{kind}"
            if edge_id in edge_ids:
                return
            edge_ids.add(edge_id)
            edges.append(
                {
                    "id": edge_id,
                    "source": source_id,
                    "target": target_id,
                    "kind": kind,
                    "detail": detail,
                }
            )

        artifact_node = add_node(
            "artifact:" + artifact_id,
            "artifact",
            str(evidence.get("relative_path") or artifact_id),
            "registered",
            artifact_id=artifact_id,
            job_id=evidence.get("job_id"),
            sha256=evidence.get("sha256"),
            domain=evidence.get("domain"),
            artifact_type=evidence.get("artifact_type"),
            source_project=evidence.get("source_project"),
            authority="ingest_evidence",
        )

        container_identity = str(
            source_identity.get("container_identity") or ""
        ).strip()
        container_node = ""
        if container_identity:
            container_node = add_node(
                "source-container:" + container_identity,
                "source_container",
                str(source.get("name") or "Source container"),
                "immutable",
                identity=container_identity,
                sha256=source_identity.get("container_sha256") or source.get("sha256"),
                project=source.get("project"),
                authority=str(
                    source_identity.get("identity_authority") or "evidence_engine"
                ),
                derived_engines_may_rewrite=False,
            )

        content_identity = str(source_identity.get("content_identity") or "").strip()
        content_node = ""
        if content_identity:
            content_node = add_node(
                "source-content:" + content_identity,
                "source_content",
                "Exact source content",
                "immutable",
                identity=content_identity,
                sha256=source_identity.get("content_sha256") or evidence.get("sha256"),
                size_bytes=source_identity.get("size_bytes"),
                hash_algorithm=source_identity.get("hash_algorithm") or "sha256",
                path_independent=bool(
                    source_identity.get("content_identity_path_independent", True)
                ),
                authority=str(
                    source_identity.get("identity_authority") or "evidence_engine"
                ),
                derived_engines_may_rewrite=False,
            )

        occurrence_identity = str(
            source_identity.get("occurrence_identity") or ""
        ).strip()
        occurrence_node = ""
        if occurrence_identity:
            occurrence_node = add_node(
                occurrence_identity,
                "source_occurrence",
                str(
                    source_identity.get("logical_path")
                    or evidence.get("relative_path")
                    or occurrence_identity
                ),
                "preserved",
                identity=occurrence_identity,
                occurrence_sha256=source_identity.get("occurrence_sha256"),
                logical_path=source_identity.get("logical_path"),
                trusted_manifest=bool(source_identity.get("trusted_manifest")),
                manifest_declared_sha256=source_identity.get(
                    "manifest_declared_sha256"
                ),
                manifest_hash_verified=bool(
                    source_identity.get("manifest_hash_verified")
                ),
                authority=str(
                    source_identity.get("identity_authority") or "evidence_engine"
                ),
                derived_engines_may_rewrite=False,
            )

        archive_node = ""
        archive_path = str(archive.get("archive_path") or "").strip()
        if archive:
            archive_node = add_node(
                "source-archive:" + artifact_id,
                "immutable_archive",
                "Immutable source archive",
                "verified" if archive.get("verified", True) else "unverified",
                schema=archive.get("schema"),
                archive_path=archive_path or None,
                sha256=archive.get("sha256"),
                size_bytes=archive.get("size_bytes"),
                immutable=bool(archive.get("immutable", True)),
                write_once=bool(archive.get("write_once", True)),
                derived_engines_may_rewrite=False,
            )

        anchor_id = str(
            governor.get("evidence_anchor_id")
            or source_identity.get("evidence_anchor_id")
            or ""
        ).strip()
        anchor_node = ""
        if anchor_id:
            anchor_node = add_node(
                anchor_id,
                "evidence_anchor",
                "Evidence anchor",
                str(governor.get("credit_status") or "assigned"),
                anchor_id=anchor_id,
                anchor_basis=governor.get("anchor_basis"),
                canonical_artifact_id=governor.get("canonical_artifact_id"),
                canonical_content_sha256=governor.get(
                    "canonical_content_sha256"
                ),
                credit_status=governor.get("credit_status"),
                incremental_evidence_credit=governor.get(
                    "incremental_evidence_credit"
                ),
                is_canonical_anchor=bool(governor.get("is_canonical_anchor")),
                authority="evidence_governor",
                derived_engines_may_override=False,
            )

        tier_node = ""
        if source_tier:
            tier_status = str(source_tier.get("status") or "unresolved").strip()
            normalized_tier = str(
                source_tier.get("normalized_tier") or ""
            ).strip().lower()
            tier_node = add_node(
                "source-tier:" + artifact_id,
                "source_tier_assignment",
                (
                    "Source tier " + normalized_tier.upper()
                    if normalized_tier
                    else "Source tier unresolved"
                ),
                tier_status,
                schema=source_tier.get("schema"),
                normalized_tier=normalized_tier or None,
                declared_source_tier=source_tier.get("declared_source_tier"),
                decision_basis=source_tier.get("decision_basis"),
                authority=source_tier.get("assignment_authority")
                or source_tier.get("tier_authority")
                or "evidence_engine",
                downstream_reinterpretation_allowed=False,
            )

        if container_node and occurrence_node:
            add_edge(
                container_node,
                occurrence_node,
                "contains_occurrence",
                authority="evidence_engine",
            )
        if content_node and occurrence_node:
            add_edge(
                content_node,
                occurrence_node,
                "instantiates_occurrence",
                authority="evidence_engine",
            )
        if occurrence_node and archive_node:
            add_edge(
                occurrence_node,
                archive_node,
                "archived_as",
                immutable=True,
            )
        if occurrence_node:
            add_edge(
                occurrence_node,
                artifact_node,
                "ingested_as",
                source_facts_rewriteable=False,
            )
        if anchor_node:
            add_edge(
                artifact_node,
                anchor_node,
                "credited_to",
                credit_status=governor.get("credit_status"),
                incremental_evidence_credit=governor.get(
                    "incremental_evidence_credit"
                ),
            )
        if tier_node:
            add_edge(
                artifact_node,
                tier_node,
                "assigned_source_tier",
                reinterpretation_allowed=False,
            )

        duplicate_of = str(
            governor.get("duplicate_of_artifact_id") or ""
        ).strip()
        if duplicate_of and duplicate_of != artifact_id:
            canonical_node = add_node(
                "artifact:" + duplicate_of,
                "artifact_reference",
                "Canonical evidence artifact",
                "canonical_reference",
                artifact_id=duplicate_of,
                authority="evidence_governor",
            )
            add_edge(
                artifact_node,
                canonical_node,
                "duplicate_of",
                authority="evidence_governor",
                incremental_evidence_credit=governor.get(
                    "incremental_evidence_credit"
                ),
            )

        for raw in projection_rows:
            projection = dict(raw)
            destination = str(projection.get("destination") or "").strip()
            if not destination:
                continue
            projection_node = add_node(
                f"projection:{artifact_id}:{destination}",
                "native_projection",
                destination.replace("_", " ").title(),
                str(projection.get("status") or ""),
                artifact_id=artifact_id,
                destination=destination,
                fingerprint=projection.get("fingerprint"),
                projection_detail=self._loads(
                    projection.get("detail_json") or "{}", {}
                ),
                authority="derived_projection",
            )
            add_edge(
                artifact_node,
                projection_node,
                "projects_to",
                source_facts_rewriteable=False,
            )

        missing: list[str] = []
        for label, node_id in (
            ("source_container_identity", container_node),
            ("source_content_identity", content_node),
            ("source_occurrence_identity", occurrence_node),
            ("immutable_source_archive", archive_node),
            ("evidence_anchor", anchor_node),
            ("source_tier_assignment", tier_node),
        ):
            if not node_id:
                missing.append(label)

        by_kind: dict[str, int] = {}
        for node in nodes:
            by_kind[str(node.get("kind") or "unknown")] = (
                by_kind.get(str(node.get("kind") or "unknown"), 0) + 1
            )

        return {
            "ok": True,
            "schema": PROVENANCE_GRAPH_SCHEMA,
            "artifact_id": artifact_id,
            "lineage_complete": not missing,
            "nodes": nodes,
            "edges": edges,
            "summary": {
                "nodes": len(nodes),
                "edges": len(edges),
                "by_kind": by_kind,
            },
            "uncertainty": {
                "status": "complete" if not missing else "partial",
                "missing_authoritative_components": missing,
                "inferred_components": [],
                "unknowns_preserved": True,
            },
            "policy": {
                "source_fact_authority": "evidence_engine",
                "duplicate_credit_authority": "evidence_governor",
                "source_tier_authority": "evidence_engine",
                "derived_engines_may_rewrite_source_facts": False,
                "graph_is_read_model": True,
                "raw_source_bytes_embedded": False,
                "missing_components_are_inferred": False,
            },
        }

    def artifact_state(self, artifact_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM ingest_evidence WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
            projections = c.execute(
                """
                SELECT * FROM ingest_projections
                WHERE artifact_id=? ORDER BY destination
                """,
                (artifact_id,),
            ).fetchall()
            system = c.execute(
                "SELECT * FROM ingest_system_candidates WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
        evidence = None
        if row is not None:
            evidence = dict(row)
            evidence["people"] = self._loads(evidence.pop("people_json"), {})
            evidence["source"] = self._loads(evidence.pop("source_json"), {})
            evidence["metadata"] = self._loads(evidence.pop("metadata_json"), {})
        projection_rows = []
        for raw in projections:
            item = dict(raw)
            item["detail"] = self._loads(item.pop("detail_json"), {})
            projection_rows.append(item)
        system_item = None
        if system is not None:
            system_item = dict(system)
            system_item["metadata"] = self._loads(system_item.pop("metadata_json"), {})
        by_destination = {
            item["destination"]: item["status"]
            for item in projection_rows
        }
        expected_core = {
            "evidence": "stored",
            "learning": "source_registered",
            "memory_provenance": "stored",
        }
        required = set(expected_core)
        retired = by_destination.get("learning") in {"superseded", "rejected"}
        complete = (
            not retired
            and all(
                by_destination.get(destination) == expected_status
                for destination, expected_status in expected_core.items()
            )
        )
        core_status = {
            destination: {
                "expected": expected_status,
                "actual": by_destination.get(destination),
                "ok": by_destination.get(destination) == expected_status,
            }
            for destination, expected_status in expected_core.items()
        }
        return {
            "ok": True,
            "schema": SCHEMA,
            "artifact_id": artifact_id,
            "evidence": evidence,
            "evidence_coverage_vector": self.evidence_coverage_vector(artifact_id),
            "provenance_lineage": self.provenance_lineage(artifact_id),
            "projections": projection_rows,
            "system_candidate": system_item,
            "required_core_destinations": sorted(required),
            "core_projection_status": core_status,
            "core_projection_complete": complete,
            "retired": retired,
            "terminal": complete or retired,
        }

    def coverage(self, artifact_ids: list[str]) -> dict[str, Any]:
        """Return native core coverage for an explicit ingest artifact inventory."""
        refs = sorted({
            str(value or "").strip()
            for value in artifact_ids
            if str(value or "").strip()
        })
        states = {
            artifact_id: {
                "evidence": False,
                "projections": {},
            }
            for artifact_id in refs
        }
        if refs:
            with self.connect() as c:
                for offset in range(0, len(refs), 400):
                    chunk = refs[offset:offset + 400]
                    placeholders = ",".join("?" for _ in chunk)
                    evidence_rows = c.execute(
                        f"""
                        SELECT artifact_id
                        FROM ingest_evidence
                        WHERE artifact_id IN ({placeholders})
                        """,
                        chunk,
                    ).fetchall()
                    for row in evidence_rows:
                        states[str(row["artifact_id"])]["evidence"] = True
                    projection_rows = c.execute(
                        f"""
                        SELECT artifact_id,destination,status
                        FROM ingest_projections
                        WHERE artifact_id IN ({placeholders})
                        """,
                        chunk,
                    ).fetchall()
                    for row in projection_rows:
                        artifact_id = str(row["artifact_id"])
                        states[artifact_id]["projections"][
                            str(row["destination"])
                        ] = str(row["status"])

        complete_ids: list[str] = []
        retired_ids: list[str] = []
        incomplete_ids: list[str] = []
        missing_ids: list[str] = []
        core_failures: list[dict[str, str]] = []
        expected = {
            "evidence": "stored",
            "learning": "source_registered",
            "memory_provenance": "stored",
        }
        failure_statuses = {"failed", "blocked", "analysis_failed"}
        for artifact_id in refs:
            state = states[artifact_id]
            projections = state["projections"]
            if not state["evidence"]:
                missing_ids.append(artifact_id)
                continue
            learning_status = str(projections.get("learning") or "")
            if learning_status in {"superseded", "rejected"}:
                retired_ids.append(artifact_id)
                continue
            if all(
                str(projections.get(destination) or "") == status
                for destination, status in expected.items()
            ):
                complete_ids.append(artifact_id)
            else:
                incomplete_ids.append(artifact_id)
            for destination in expected:
                status = str(projections.get(destination) or "")
                if status in failure_statuses:
                    core_failures.append({
                        "artifact_id": artifact_id,
                        "destination": destination,
                        "status": status,
                    })

        return {
            "ok": not missing_ids and not incomplete_ids and not core_failures,
            "schema": SCHEMA,
            "artifacts_requested": len(refs),
            "evidence_present": len(refs) - len(missing_ids),
            "core_complete": len(complete_ids),
            "retired": len(retired_ids),
            "core_incomplete": len(incomplete_ids),
            "missing": len(missing_ids),
            "complete_ids": complete_ids,
            "retired_ids": retired_ids,
            "incomplete_ids": incomplete_ids,
            "missing_ids": missing_ids,
            "core_failures": core_failures,
        }


    def state(self, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(int(limit), 1000))
        with self.connect() as c:
            total = int(c.execute("SELECT COUNT(*) FROM ingest_evidence").fetchone()[0])
            core_complete = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM ingest_evidence e
                    WHERE EXISTS(
                        SELECT 1 FROM ingest_projections p
                        WHERE p.artifact_id=e.artifact_id
                          AND p.destination='evidence'
                          AND p.status='stored'
                    )
                    AND EXISTS(
                        SELECT 1 FROM ingest_projections p
                        WHERE p.artifact_id=e.artifact_id
                          AND p.destination='learning'
                          AND p.status='source_registered'
                    )
                    AND EXISTS(
                        SELECT 1 FROM ingest_projections p
                        WHERE p.artifact_id=e.artifact_id
                          AND p.destination='memory_provenance'
                          AND p.status='stored'
                    )
                    """
                ).fetchone()[0]
            )
            retired = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM ingest_evidence e
                    WHERE EXISTS(
                        SELECT 1 FROM ingest_projections p
                        WHERE p.artifact_id=e.artifact_id
                          AND p.destination='learning'
                          AND p.status IN ('superseded','rejected')
                    )
                    """
                ).fetchone()[0]
            )
            rows = c.execute(
                """
                SELECT artifact_id,destination,status,fingerprint,detail_json,
                       created_at,updated_at
                FROM ingest_projections
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            grouped = c.execute(
                """
                SELECT destination,status,COUNT(*) AS n
                FROM ingest_projections
                GROUP BY destination,status
                ORDER BY destination,status
                """
            ).fetchall()
            systems = int(c.execute("SELECT COUNT(*) FROM ingest_system_candidates").fetchone()[0])
        projections = []
        for row in rows:
            item = dict(row)
            item["detail"] = self._loads(item.pop("detail_json"), {})
            projections.append(item)
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {
                "artifacts": total,
                "core_complete": core_complete,
                "retired": retired,
                "core_incomplete": max(0, total - core_complete - retired),
                "system_candidates": systems,
                "by_destination": [
                    {
                        "destination": row["destination"],
                        "status": row["status"],
                        "count": int(row["n"]),
                    }
                    for row in grouped
                ],
            },
            "projections": projections,
        }
