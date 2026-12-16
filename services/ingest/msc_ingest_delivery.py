from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse, urlencode
from urllib.request import Request, urlopen

from msc_ingest_store import IngestStore, utc_now
from msc_ingest_route_contract import route_parts, registered_prefix_matches
from msc_ingest_integrity import inspect_source, SourceIntegrityError
from msc_ingest_handoff_contract import configured_contract, validate_capability, validate_receipt, identity, census, install_receipt_evidence, accept_evidence, record_diagnostic, receipt_authenticity, cancel_handoff, replay_snapshot, authorize_replay, canonical_digest, stopped_page, receipt_scan, invariant_audit, credential_snapshot, credential_rearm
from msc_ingest_delivery_recovery import (install as install_recovery, request_json, DeliveryFailure,
    destination_key, sha as payload_sha, reserve, finish, reconcile_receipt, heartbeat, begin_send)


@dataclass(frozen=True)
class AdapterSpec:
    adapter_id: str
    title: str
    env_var: str
    domains: tuple[str, ...]
    route_prefixes: tuple[str, ...]
    description: str


ADAPTERS: tuple[AdapterSpec, ...] = (
    AdapterSpec(
        "person-store",
        "Person Store",
        "MSC_INGEST_PERSON_STORE_URL",
        ("person",),
        ("person/", "people/"),
        "Person-scoped profile and person artifacts.",
    ),
    AdapterSpec(
        "growth-engine",
        "Growth Engine",
        "MSC_INGEST_GROWTH_URL",
        ("growth",),
        ("growth/",),
        "Approved person-scoped growth/runtime artifacts.",
    ),
    AdapterSpec(
        "knowledge-fabric",
        "Knowledge Fabric",
        "MSC_INGEST_KNOWLEDGE_URL",
        ("knowledge", "timeline"),
        ("knowledge/", "timeline/"),
        "Knowledge, memory, timeline, and event-ledger artifacts.",
    ),
    AdapterSpec(
        "calibration-candidate-registry",
        "Calibration Candidate Registry",
        "MSC_INGEST_CALIBRATION_CANDIDATE_URL",
        ("calibration",),
        ("calibration/candidates/",),
        "Candidate-only calibration handoff; never controlling calibration state.",
    ),
    AdapterSpec(
        "financial-candidate-registry",
        "Financial Candidate Registry",
        "MSC_INGEST_FINANCIAL_CANDIDATE_URL",
        ("financial",),
        ("financial/candidates/",),
        "Review-gated Financial Node candidate intake; never direct account or transaction mutation.",
    ),
    AdapterSpec(
        "medical-candidate-registry",
        "Medical Candidate Registry",
        "MSC_INGEST_MEDICAL_CANDIDATE_URL",
        ("medical",),
        ("medical/candidates/",),
        "Review-gated Medical Node candidate intake; never direct medical record mutation.",
    ),
    AdapterSpec(
        "calendar-candidate-registry",
        "Calendar Candidate Registry",
        "MSC_INGEST_CALENDAR_CANDIDATE_URL",
        ("calendar",),
        ("calendar/candidates/",),
        "Review-gated Calendar Node candidate intake; extracted dates remain candidates.",
    ),
    AdapterSpec(
        "relational-candidate-registry",
        "Relational Candidate Registry",
        "MSC_INGEST_RELATIONAL_CANDIDATE_URL",
        ("relational",),
        ("relational/candidates/",),
        "Review-gated Relational Node candidate intake; never direct relationship-state calibration.",
    ),
    AdapterSpec(
        "project-artifact-archive",
        "Project Artifact Archive",
        "MSC_INGEST_ARCHIVE_URL",
        ("archive",),
        ("archive/", "project/"),
        "Explicitly rerouted generic project artifacts.",
    ),
)


Transport = Callable[[str, dict[str, Any], float], dict[str, Any]]


def _configured_endpoint(spec: AdapterSpec) -> Optional[str]:
    value = os.environ.get(spec.env_var, "").strip()
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        return None
    return value.rstrip("/")


def _normalize_route_prefix(value: str) -> str:
    prefix = str(value or "").strip().lower().lstrip("/")
    while "//" in prefix:
        prefix = prefix.replace("//", "/")
    return prefix.rstrip("/")


def _route_matches(route: str, prefix: str) -> bool:
    return registered_prefix_matches(route, prefix)


def adapter_status() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for spec in ADAPTERS:
        endpoint = _configured_endpoint(spec)
        row = asdict(spec)
        row["domains"] = list(spec.domains)
        row["route_prefixes"] = list(spec.route_prefixes)
        row["configured"] = bool(endpoint)
        row["endpoint"] = endpoint
        row["mode"] = "HTTP_JSON_INLINE_V1"
        rows.append(row)
    return rows


def select_adapter(envelope: dict[str, Any]) -> AdapterSpec:
    artifact = envelope.get("artifact") or {}
    approval = envelope.get("approval") or {}
    domain = str(artifact.get("domain") or "").strip().lower()
    route = str(approval.get("effective_route") or "").strip().lower()
    if not route_parts(route) or route.startswith("review/"):
        raise ValueError("unsupported or unresolved downstream destination")

    # Calibration is intentionally domain-first so a reroute cannot turn a
    # calibration candidate into a controlling or unrelated destination.
    if domain == "calibration":
        spec = next(x for x in ADAPTERS if x.adapter_id == "calibration-candidate-registry")
        if not _route_matches(route, "calibration/candidates"):
            raise ValueError("calibration artifacts must remain under calibration/candidates")
        return spec

    # Explicit route overrides can select a known safe adapter. Unknown routes
    # fail closed rather than falling through to a generic writer.
    for spec in ADAPTERS:
        if any(_route_matches(route, prefix) for prefix in spec.route_prefixes):
            return spec

    raise ValueError(f"no downstream adapter for domain={domain!r} route={route!r}")


def validate_envelope(envelope: dict[str, Any]) -> tuple[AdapterSpec, list[str]]:
    problems: list[str] = []
    if envelope.get("schema") != "MSC-INGEST-PROMOTION-ENVELOPE-1.0":
        problems.append("unsupported promotion envelope schema")
    if envelope.get("mode") != "HANDOFF_ONLY":
        problems.append("promotion envelope is not HANDOFF_ONLY")
    if envelope.get("authoritative_write_performed") is not False:
        problems.append("authoritative_write_performed must be false")

    artifact = envelope.get("artifact") or {}
    approval = envelope.get("approval") or {}
    if not envelope.get("artifact_id"):
        problems.append("artifact_id is required")
    if not approval.get("decision_id"):
        problems.append("approval decision_id is required")
    if not approval.get("effective_route"):
        problems.append("effective_route is required")
    if not artifact.get("sha256"):
        problems.append("artifact sha256 is required")
    if not artifact.get("staged_path"):
        problems.append("staged_path is required")

    adapter = select_adapter(envelope)
    if adapter.adapter_id in {"person-store", "growth-engine"}:
        if not approval.get("effective_person_ref"):
            problems.append(f"{adapter.adapter_id} requires effective_person_ref")
    if adapter.adapter_id == "knowledge-fabric" and not approval.get("effective_person_ref"):
        metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
        related = metadata.get("related_person_refs")
        package = metadata.get("package") if isinstance(metadata.get("package"), dict) else {}
        if not (isinstance(related, list) and related) and not package.get("project_scoped"):
            problems.append("knowledge-fabric requires a primary person or project-scoped related-person provenance")

    return adapter, problems


def default_transport(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    return request_json(url,payload,timeout)


class IngestDelivery:
    """Receipt-driven HTTP handoff boundary for approved ingest artifacts.

    The delivery ledger is stored in ingest-owned SQLite. Destination services
    remain authoritative and are reached only through explicitly configured HTTP
    APIs; no downstream database or volume is opened here.
    """

    def __init__(
        self,
        store: IngestStore,
        *,
        transport: Optional[Transport] = None,
        max_inline_bytes: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
    ) -> None:
        self.store = store
        self.transport = transport or default_transport
        self._custom_transport = transport is not None
        self.max_inline_bytes = int(
            max_inline_bytes
            if max_inline_bytes is not None
            else os.environ.get("MSC_INGEST_DELIVERY_MAX_BYTES", str(8 * 1024 * 1024))
        )
        self.timeout_seconds = float(
            timeout_seconds
            if timeout_seconds is not None
            else os.environ.get("MSC_INGEST_DELIVERY_TIMEOUT_SECONDS", "10")
        )
        if not 0 < self.timeout_seconds <= 30:
            raise ValueError("delivery_timeout_must_be_between_zero_and_30_seconds")
        self.initialize()

    def initialize(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS delivery_attempts (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    attempt_id TEXT NOT NULL UNIQUE,
                    job_id TEXT NOT NULL,
                    artifact_id TEXT NOT NULL,
                    decision_id TEXT NOT NULL,
                    adapter_id TEXT,
                    endpoint TEXT,
                    envelope_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    receipt_id TEXT,
                    error TEXT,
                    response_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    finished_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_delivery_artifact
                ON delivery_attempts(artifact_id, seq DESC);

                CREATE INDEX IF NOT EXISTS idx_delivery_status
                ON delivery_attempts(status, seq DESC);

                CREATE TABLE IF NOT EXISTS delivery_claims (
                    artifact_id TEXT NOT NULL,
                    decision_id TEXT NOT NULL,
                    envelope_sha256 TEXT NOT NULL,
                    owner_token TEXT NOT NULL,
                    adapter_id TEXT NOT NULL,
                    claimed_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    PRIMARY KEY(artifact_id, decision_id, envelope_sha256)
                );

                CREATE INDEX IF NOT EXISTS idx_delivery_claim_expiry
                ON delivery_claims(expires_at);

                CREATE TABLE IF NOT EXISTS adapter_registry (
                    adapter_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    endpoint TEXT,
                    env_var TEXT NOT NULL DEFAULT '',
                    domains_json TEXT NOT NULL DEFAULT '[]',
                    route_prefixes_json TEXT NOT NULL DEFAULT '[]',
                    description TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    builtin INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_adapter_registry_enabled
                ON adapter_registry(enabled, updated_at DESC);
                """
            )
            install_recovery(c)
            install_receipt_evidence(c)
        self._bootstrap_adapter_registry()

    def _bootstrap_adapter_registry(self) -> None:
        ts = utc_now()
        with self.store.connect() as c:
            for spec in ADAPTERS:
                c.execute(
                    """
                    INSERT INTO adapter_registry(
                        adapter_id,title,endpoint,env_var,domains_json,
                        route_prefixes_json,description,enabled,builtin,
                        created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(adapter_id) DO NOTHING
                    """,
                    (
                        spec.adapter_id,
                        spec.title,
                        None,
                        spec.env_var,
                        json.dumps(list(spec.domains), sort_keys=True),
                        json.dumps(
                            [_normalize_route_prefix(x) for x in spec.route_prefixes],
                            sort_keys=True,
                        ),
                        spec.description,
                        1,
                        1,
                        ts,
                        ts,
                    ),
                )

    @staticmethod
    def _valid_endpoint(value: Any) -> Optional[str]:
        endpoint = str(value or "").strip()
        if not endpoint:
            return None
        parsed = urlparse(endpoint)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
        ):
            raise ValueError(
                "adapter endpoint must be an http(s) URL without embedded credentials"
            )
        return endpoint.rstrip("/")

    @staticmethod
    def _valid_adapter_id(value: Any) -> str:
        adapter_id = str(value or "").strip().lower()
        if (
            not adapter_id
            or len(adapter_id) > 64
            or not adapter_id[0].isalnum()
            or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-" for ch in adapter_id)
        ):
            raise ValueError(
                "adapter_id must be 1-64 lowercase letters, numbers, or hyphens"
            )
        return adapter_id

    @staticmethod
    def _decode_string_list(value: Any, *, field: str) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError(f"{field} must be a list")
        output = []
        seen = set()
        for raw in value:
            item = str(raw or "").strip().lower()
            if not item:
                continue
            if field == "route_prefixes":
                item = _normalize_route_prefix(item)
                if not item or "://" in item or ".." in item.split("/"):
                    raise ValueError("invalid route prefix")
            elif any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for ch in item):
                raise ValueError("invalid adapter domain")
            if item not in seen:
                seen.add(item)
                output.append(item)
        return output

    @staticmethod
    def _registry_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        try:
            item["domains"] = json.loads(item.pop("domains_json") or "[]")
        except json.JSONDecodeError:
            item["domains"] = []
        try:
            item["route_prefixes"] = json.loads(
                item.pop("route_prefixes_json") or "[]"
            )
        except json.JSONDecodeError:
            item["route_prefixes"] = []
        item["enabled"] = bool(item["enabled"])
        item["builtin"] = bool(item["builtin"])
        return item

    def adapter_status(self) -> list[dict[str, Any]]:
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM adapter_registry
                ORDER BY builtin DESC, title COLLATE NOCASE, adapter_id
                """
            ).fetchall()
        output = []
        for row in rows:
            item = self._registry_item(row)
            endpoint = self._valid_endpoint(item.get("endpoint"))
            source = "registry"
            if endpoint is None and item.get("env_var"):
                env_value = os.environ.get(str(item["env_var"]), "").strip()
                if env_value:
                    try:
                        endpoint = self._valid_endpoint(env_value)
                        source = "environment"
                    except ValueError:
                        endpoint = None
                        source = "invalid_environment"
            item["endpoint"] = endpoint
            item["endpoint_source"] = source if endpoint else None
            item["configured"] = bool(item["enabled"] and endpoint)
            item["mode"] = "HTTP_JSON_INLINE_V1"
            output.append(item)
        return output

    def _enabled_specs(self) -> list[tuple[AdapterSpec, dict[str, Any]]]:
        output = []
        for item in self.adapter_status():
            if not item.get("enabled"):
                continue
            spec = AdapterSpec(
                str(item["adapter_id"]),
                str(item.get("title") or item["adapter_id"]),
                str(item.get("env_var") or ""),
                tuple(item.get("domains") or []),
                tuple(item.get("route_prefixes") or []),
                str(item.get("description") or ""),
            )
            output.append((spec, item))
        return output

    def _endpoint_for(self, spec: AdapterSpec) -> Optional[str]:
        for candidate, item in self._enabled_specs():
            if candidate.adapter_id == spec.adapter_id:
                return item.get("endpoint")
        return None

    @staticmethod
    def _configuration_error(spec: AdapterSpec) -> str:
        if spec.env_var:
            return f"{spec.env_var} is not configured"
        return f"{spec.adapter_id} has no configured endpoint"

    def select_adapter(self, envelope: dict[str, Any]) -> AdapterSpec:
        artifact = envelope.get("artifact") or {}
        approval = envelope.get("approval") or {}
        domain = str(artifact.get("domain") or "").strip().lower()
        route = str(
            approval.get("effective_route") or ""
        ).strip().lower()
        if not route_parts(route) or route.startswith("review/"):
            raise ValueError("unsupported or unresolved downstream destination")
        specs = self._enabled_specs()

        if domain == "calibration":
            if not _route_matches(route, "calibration/candidates"):
                raise ValueError(
                    "calibration artifacts must remain under calibration/candidates"
                )
            matches = [
                spec
                for spec, _item in specs
                if spec.adapter_id == "calibration-candidate-registry"
            ]
            if not matches:
                raise ValueError(
                    "calibration-candidate-registry is disabled or unavailable"
                )
            return matches[0]

        route_candidates: list[tuple[int, AdapterSpec]] = []
        for spec, _item in specs:
            matched = [
                _normalize_route_prefix(prefix)
                for prefix in spec.route_prefixes
                if _route_matches(route, prefix)
            ]
            if matched:
                route_candidates.append(
                    (max(len(prefix.split("/")) for prefix in matched), spec)
                )
        if route_candidates:
            specificity = max(score for score, _spec in route_candidates)
            route_matches = [
                spec
                for score, spec in route_candidates
                if score == specificity
            ]
            unique = {
                spec.adapter_id: spec for spec in route_matches
            }
            if len(unique) > 1:
                raise ValueError(
                    "ambiguous adapter route mapping at equal specificity: "
                    + ", ".join(sorted(unique))
                )
            return next(iter(unique.values()))

        raise ValueError(
            f"no downstream adapter for domain={domain!r} route={route!r}"
        )

    def upsert_adapter(self, raw: dict[str, Any]) -> dict[str, Any]:
        adapter_id = self._valid_adapter_id(raw.get("adapter_id"))
        title = str(raw.get("title") or adapter_id).strip()[:200] or adapter_id
        endpoint = self._valid_endpoint(raw.get("endpoint"))
        domains = self._decode_string_list(raw.get("domains"), field="domains")
        prefixes = self._decode_string_list(
            raw.get("route_prefixes"), field="route_prefixes"
        )
        description = str(raw.get("description") or "").strip()[:4000]
        enabled = bool(raw.get("enabled", True))
        env_var = str(raw.get("env_var") or "").strip()[:128]
        if not domains and not prefixes:
            raise ValueError(
                "adapter requires at least one domain or route prefix"
            )
        if adapter_id == "calibration-candidate-registry":
            if "calibration" not in domains:
                raise ValueError(
                    "calibration-candidate-registry must retain calibration domain"
                )
            if not any(
                _route_matches("calibration/candidates", prefix)
                for prefix in prefixes
            ):
                raise ValueError(
                    "calibration-candidate-registry must retain calibration/candidates route"
                )
        elif "calibration" in domains or any(
            _route_matches("calibration/candidates", prefix)
            or _route_matches(prefix, "calibration/candidates")
            for prefix in prefixes
        ):
            raise ValueError(
                "calibration candidate routing is reserved for calibration-candidate-registry"
            )

        ts = utc_now()
        with self.store.connect() as c:
            prior = c.execute(
                "SELECT builtin,created_at,env_var FROM adapter_registry WHERE adapter_id=?",
                (adapter_id,),
            ).fetchone()
            builtin = int(prior["builtin"]) if prior else 0
            created_at = str(prior["created_at"]) if prior else ts
            if prior and not env_var:
                env_var = str(prior["env_var"] or "")
            c.execute(
                """
                INSERT INTO adapter_registry(
                    adapter_id,title,endpoint,env_var,domains_json,
                    route_prefixes_json,description,enabled,builtin,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(adapter_id) DO UPDATE SET
                    title=excluded.title,
                    endpoint=excluded.endpoint,
                    env_var=excluded.env_var,
                    domains_json=excluded.domains_json,
                    route_prefixes_json=excluded.route_prefixes_json,
                    description=excluded.description,
                    enabled=excluded.enabled,
                    updated_at=excluded.updated_at
                """,
                (
                    adapter_id,
                    title,
                    endpoint,
                    env_var,
                    json.dumps(domains, sort_keys=True),
                    json.dumps(prefixes, sort_keys=True),
                    description,
                    int(enabled),
                    builtin,
                    created_at,
                    ts,
                ),
            )
        item = next(
            row for row in self.adapter_status()
            if row["adapter_id"] == adapter_id
        )
        self.store.event(
            job_id=None,
            artifact_id=None,
            event_type="ADAPTER_REGISTRY_UPDATED",
            detail={
                "adapter_id": adapter_id,
                "title": title,
                "enabled": enabled,
                "configured": bool(item.get("configured")),
                "domains": domains,
                "route_prefixes": prefixes,
                "endpoint_source": item.get("endpoint_source"),
            },
        )
        return item

    def disable_adapter(self, adapter_id: str) -> dict[str, Any]:
        adapter_id = self._valid_adapter_id(adapter_id)
        if adapter_id == "calibration-candidate-registry":
            raise ValueError(
                "calibration-candidate-registry cannot be removed; remap its endpoint instead"
            )
        with self.store.connect() as c:
            row = c.execute(
                "SELECT * FROM adapter_registry WHERE adapter_id=?",
                (adapter_id,),
            ).fetchone()
            if row is None:
                raise KeyError(adapter_id)
            c.execute(
                """
                UPDATE adapter_registry
                SET enabled=0,updated_at=?
                WHERE adapter_id=?
                """,
                (utc_now(), adapter_id),
            )
        return next(
            row for row in self.adapter_status()
            if row["adapter_id"] == adapter_id
        )

    def validate_envelope(
        self, envelope: dict[str, Any]
    ) -> tuple[AdapterSpec, list[str]]:
        problems: list[str] = []
        if envelope.get("schema") != "MSC-INGEST-PROMOTION-ENVELOPE-1.0":
            problems.append("unsupported promotion envelope schema")
        if envelope.get("mode") != "HANDOFF_ONLY":
            problems.append("promotion envelope is not HANDOFF_ONLY")
        if envelope.get("authoritative_write_performed") is not False:
            problems.append("authoritative_write_performed must be false")

        artifact = envelope.get("artifact") or {}
        approval = envelope.get("approval") or {}
        if not envelope.get("artifact_id"):
            problems.append("artifact_id is required")
        if not approval.get("decision_id"):
            problems.append("approval decision_id is required")
        if not approval.get("effective_route"):
            problems.append("effective_route is required")
        if not artifact.get("sha256"):
            problems.append("artifact sha256 is required")
        if not artifact.get("staged_path"):
            problems.append("staged_path is required")

        adapter = self.select_adapter(envelope)
        domain = str(artifact.get("domain") or "").strip().lower()
        if domain in {"person", "growth"} and not approval.get(
            "effective_person_ref"
        ):
            problems.append(
                f"{domain} artifacts require effective_person_ref "
                "regardless of adapter mapping"
            )
        if (
            domain in {"knowledge", "timeline"}
            and not approval.get("effective_person_ref")
        ):
            metadata = (
                artifact.get("metadata")
                if isinstance(artifact.get("metadata"), dict)
                else {}
            )
            related = metadata.get("related_person_refs")
            package = (
                metadata.get("package")
                if isinstance(metadata.get("package"), dict)
                else {}
            )
            if not (
                isinstance(related, list) and related
            ) and not package.get("project_scoped"):
                problems.append(
                    "knowledge/timeline artifacts require a primary person or "
                    "project-scoped related-person provenance regardless of "
                    "adapter mapping"
                )
        return adapter, problems

    @staticmethod
    def envelope_sha256(envelope: dict[str, Any]) -> str:
        # Adapter availability is transport state appended by the API, not part
        # of the approved artifact revision. Hash only the stable promotion
        # envelope so ready-queue checks and dispatch receipts compare the same
        # logical handoff even if endpoint configuration changes.
        stable = dict(envelope)
        stable.pop("adapter", None)
        raw = json.dumps(stable, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _row(row: Any) -> Optional[dict[str, Any]]:
        if row is None:
            return None
        result = dict(row)
        raw = result.pop("response_json", "{}")
        try:
            result["response"] = json.loads(raw or "{}")
        except json.JSONDecodeError:
            result["response"] = {"_raw": raw}
        return result

    def _insert_attempt(
        self,
        envelope: dict[str, Any],
        *,
        adapter_id: Optional[str],
        endpoint: Optional[str],
        status: str,
        error: Optional[str] = None,
        receipt_id: Optional[str] = None,
        response: Optional[dict[str, Any]] = None,
        finished: bool = True,
        conn=None,
    ) -> dict[str, Any]:
        attempt_id = "del_" + uuid.uuid4().hex
        created_at = utc_now()
        finished_at = utc_now() if finished else None
        from contextlib import nullcontext
        with (nullcontext(conn) if conn is not None else self.store.connect()) as c:
            if status=="DELIVERED":
                prior=c.execute("""SELECT * FROM delivery_attempts WHERE artifact_id=? AND decision_id=?
                    AND envelope_sha256=? AND status='DELIVERED' ORDER BY seq DESC LIMIT 1""",
                    (envelope.get("artifact_id"),(envelope.get("approval") or {}).get("decision_id"),self.envelope_sha256(envelope))).fetchone()
                if prior:
                    if prior["receipt_id"]!=receipt_id:
                        raise ValueError("receipt_conflict")
                    return self._row(prior)
            c.execute(
                """
                INSERT INTO delivery_attempts(
                    attempt_id, job_id, artifact_id, decision_id, adapter_id,
                    endpoint, envelope_sha256, status, receipt_id, error,
                    response_json, created_at, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt_id,
                    envelope.get("job_id"),
                    envelope.get("artifact_id"),
                    (envelope.get("approval") or {}).get("decision_id"),
                    adapter_id,
                    endpoint,
                    self.envelope_sha256(envelope),
                    status,
                    receipt_id,
                    error,
                    json.dumps(response or {}, sort_keys=True),
                    created_at,
                    finished_at,
                ),
            )
            row = c.execute(
                "SELECT * FROM delivery_attempts WHERE attempt_id=?", (attempt_id,)
            ).fetchone()
        return self._row(row) or {}

    def list_attempts(
        self,
        *,
        artifact_id: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self.store.connect() as c:
            if artifact_id:
                rows = c.execute(
                    "SELECT * FROM delivery_attempts WHERE artifact_id=? ORDER BY seq DESC LIMIT ?",
                    (artifact_id, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM delivery_attempts ORDER BY seq DESC LIMIT ?", (limit,)
                ).fetchall()
        return [self._row(row) for row in rows]

    def _already_delivered(self, envelope: dict[str, Any]) -> Optional[dict[str, Any]]:
        decision_id = (envelope.get("approval") or {}).get("decision_id")
        envelope_sha256 = self.envelope_sha256(envelope)
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM delivery_attempts
                WHERE artifact_id=? AND decision_id=? AND envelope_sha256=?
                  AND status='DELIVERED'
                ORDER BY seq DESC LIMIT 1
                """,
                (envelope.get("artifact_id"), decision_id, envelope_sha256),
            ).fetchone()
        return self._row(row)

    def delivered_receipt(self, envelope: dict[str, Any]) -> Optional[dict[str, Any]]:
        """Return the successful receipt for this exact approval decision, if any."""
        return self._already_delivered(envelope)

    def is_delivered(self, envelope: dict[str, Any]) -> bool:
        """Whether this exact artifact approval has already completed handoff."""
        return self.delivered_receipt(envelope) is not None

    def _claim_dispatch(
        self,
        envelope: dict[str, Any],
        *,
        adapter_id: str,
    ) -> dict[str, Any]:
        artifact_id = str(envelope.get("artifact_id") or "").strip()
        decision_id = str(
            (envelope.get("approval") or {}).get("decision_id") or ""
        ).strip()
        envelope_sha256 = self.envelope_sha256(envelope)
        owner_token = "claim_" + uuid.uuid4().hex
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="seconds")
        lease_seconds = max(30, int(self.timeout_seconds * 3) + 5)
        expires_at = (
            now_dt + timedelta(seconds=lease_seconds)
        ).isoformat(timespec="seconds")

        with self.store.connect() as c:
            # The successful-receipt check and claim creation must be one
            # serialized operation. Otherwise two request paths can both see
            # "not delivered" and send the same approval concurrently.
            c.execute("BEGIN IMMEDIATE")
            delivered = c.execute(
                """
                SELECT * FROM delivery_attempts
                WHERE artifact_id=? AND decision_id=? AND envelope_sha256=?
                  AND status='DELIVERED'
                ORDER BY seq DESC LIMIT 1
                """,
                (artifact_id, decision_id, envelope_sha256),
            ).fetchone()
            if delivered is not None:
                return {
                    "state": "delivered",
                    "delivery": self._row(delivered),
                }

            active = c.execute(
                """
                SELECT * FROM delivery_claims
                WHERE artifact_id=? AND decision_id=? AND envelope_sha256=?
                """,
                (artifact_id, decision_id, envelope_sha256),
            ).fetchone()
            if active is not None and str(active["expires_at"]) > now:
                return {
                    "state": "busy",
                    "owner_token": str(active["owner_token"]),
                    "expires_at": str(active["expires_at"]),
                }
            if active is not None:
                c.execute(
                    """
                    DELETE FROM delivery_claims
                    WHERE artifact_id=? AND decision_id=? AND envelope_sha256=?
                    """,
                    (artifact_id, decision_id, envelope_sha256),
                )
            c.execute(
                """
                INSERT INTO delivery_claims(
                    artifact_id,decision_id,envelope_sha256,owner_token,
                    adapter_id,claimed_at,expires_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    artifact_id,
                    decision_id,
                    envelope_sha256,
                    owner_token,
                    adapter_id,
                    now,
                    expires_at,
                ),
            )
        return {
            "state": "claimed",
            "owner_token": owner_token,
            "expires_at": expires_at,
        }

    def _release_dispatch_claim(
        self,
        envelope: dict[str, Any],
        owner_token: str,
    ) -> None:
        with self.store.connect() as c:
            c.execute(
                """
                DELETE FROM delivery_claims
                WHERE artifact_id=? AND decision_id=? AND envelope_sha256=?
                  AND owner_token=?
                """,
                (
                    str(envelope.get("artifact_id") or "").strip(),
                    str(
                        (envelope.get("approval") or {}).get("decision_id")
                        or ""
                    ).strip(),
                    self.envelope_sha256(envelope),
                    str(owner_token or ""),
                ),
            )

    def validate(self, envelope: dict[str, Any]) -> dict[str, Any]:
        try:
            adapter, problems = self.validate_envelope(envelope)
        except ValueError as exc:
            attempt = self._insert_attempt(
                envelope,
                adapter_id=None,
                endpoint=None,
                status="VALIDATION_FAILED",
                error=str(exc),
            )
            return {"ok": False, "validation": attempt, "problems": [str(exc)]}

        endpoint = self._endpoint_for(adapter)
        if problems:
            attempt = self._insert_attempt(
                envelope,
                adapter_id=adapter.adapter_id,
                endpoint=endpoint,
                status="VALIDATION_FAILED",
                error="; ".join(problems),
            )
            return {"ok": False, "validation": attempt, "problems": problems}

        status = "VALIDATED" if endpoint else "BLOCKED_NOT_CONFIGURED"
        error = None if endpoint else self._configuration_error(adapter)
        attempt = self._insert_attempt(
            envelope,
            adapter_id=adapter.adapter_id,
            endpoint=endpoint,
            status=status,
            error=error,
        )
        return {
            "ok": bool(endpoint),
            "adapter": next(
                (
                    item for item in self.adapter_status()
                    if item["adapter_id"] == adapter.adapter_id
                ),
                asdict(adapter),
            ),
            "configured": bool(endpoint),
            "validation": attempt,
            "problems": [] if endpoint else [error],
        }

    def _probe_half_open(self, adapter, endpoint):
        try:
            configured=json.loads(os.getenv("MSC_INGEST_ADAPTER_HEALTH_URLS","{}"))
            health=configured.get(adapter.adapter_id) if isinstance(configured,dict) else None
            if not isinstance(health,str) or not health:
                raise ValueError("health_not_configured")
            original,probe=urlparse(endpoint),urlparse(health)
            if (original.scheme,original.hostname,original.port)!=(probe.scheme,probe.hostname,probe.port):
                raise ValueError("health_origin_mismatch")
            _,headers=configured_contract(adapter.adapter_id,endpoint)
            result=request_json(health,None,min(self.timeout_seconds,5),method="GET",headers=headers)
            if result.get("ok") is not True:
                raise ValueError("health_not_ready")
        except Exception:
            raise DeliveryFailure("destination_health_unavailable") from None

    def cancel_handoff(self,job_id,artifact_id,decision_id,revision,key):
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return cancel_handoff(c,job_id,artifact_id,decision_id,revision,key,utc_now())

    def replay_preview(self,job_id,artifact_id):
        with self.store.connect() as c:
            c.execute("BEGIN")
            snapshot=replay_snapshot(c,job_id,artifact_id)
            return {"schema":"MSC-INGEST-HANDOFF-REPLAY-PREVIEW-1.0",
                    **snapshot,"preview_token":canonical_digest(snapshot),"authorization_granted":False}

    def replay_authorize(self,job_id,artifact_id,key,preview_token):
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return authorize_replay(c,job_id,artifact_id,key,preview_token)

    def stopped_queue(self,job_id,**filters):
        with self.store.connect() as c:
            c.execute("BEGIN")
            return stopped_page(c,job_id,**filters)

    def credential_recovery(self,job_id,artifact_id,key,expected_revision):
        from msc_ingest_review import IngestReview
        from msc_ingest_handoff_contract import owner_request
        with self.store.connect() as c:
            _,prior=owner_request(c,job_id,key,["credential_retry",artifact_id,expected_revision])
            if prior:
                return prior
            snapshot=credential_snapshot(c,job_id,artifact_id)
        if type(expected_revision) is not int or snapshot["revision"]!=expected_revision:
            raise ValueError("stale_review_revision")
        envelope=IngestReview(self.store,reconcile_existing=False).promotion_for_artifact(artifact_id)
        if not envelope or envelope["job_id"]!=job_id or self.envelope_sha256(envelope)!=snapshot["envelope_sha256"]:
            raise ValueError("approval_changed")
        adapter=self.select_adapter(envelope)
        endpoint=self._endpoint_for(adapter)
        if not endpoint or destination_key(adapter.adapter_id,endpoint)!=snapshot["destination_key"]:
            raise ValueError("destination_changed")
        capability,headers=configured_contract(adapter.adapter_id,endpoint)
        validate_capability(request_json(capability,None,min(5,self.timeout_seconds),method="GET",headers=headers),adapter.adapter_id)
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return credential_rearm(c,job_id,artifact_id,snapshot,key,utc_now())

    def receipt_page(self,job_id,*,after="",limit=100):
        with self.store.connect() as c:
            c.execute("BEGIN")
            return receipt_scan(c,job_id=job_id,after=after,limit=limit)

    def handoff_export(self,job_id):
        with self.store.connect() as c:
            c.execute("BEGIN")
            data=census(c,job_id)
            data["invariants"]=invariant_audit(c,job_id)
            return data

    def handoff_census(self,job_id):
        with self.store.connect() as c:
            c.execute("BEGIN")
            return census(c,job_id)

    def recover_receipt(self, envelope):
        adapter=self.select_adapter(envelope)
        endpoint=self._endpoint_for(adapter)
        if not endpoint:
            raise ValueError("destination_not_configured")
        decision=(envelope.get("approval") or {}).get("decision_id")
        with self.store.connect() as c:
            row=c.execute("SELECT * FROM ingest_delivery_operation WHERE artifact_id=? AND decision_id=?",
                          (envelope["artifact_id"],decision)).fetchone()
        if not row or row["state"]!="uncertain" or row["destination_key"]!=destination_key(adapter.adapter_id,endpoint):
            raise ValueError("uncertain_operation_required")
        if row["envelope_sha256"]!=self.envelope_sha256(envelope):
            raise ValueError("reconciliation_envelope_checksum_conflict")
        try:
            configured=json.loads(os.getenv("MSC_INGEST_RECEIPT_QUERY_URLS","{}"))
            lookup=configured.get(adapter.adapter_id) if isinstance(configured,dict) else None
        except ValueError:
            lookup=None
        if not isinstance(lookup,str) or not lookup:
            raise ValueError("receipt_query_contract_not_configured")
        original,query=urlparse(endpoint),urlparse(lookup)
        if (original.scheme,original.hostname,original.port)!=(query.scheme,query.hostname,query.port) or query.query or query.fragment:
            raise ValueError("receipt_query_origin_mismatch")
        url=lookup+"?"+urlencode({"idempotency_key":row["operation_key"],"payload_sha256":row["payload_sha256"]})
        _,headers=configured_contract(adapter.adapter_id,endpoint)
        capability,_=configured_contract(adapter.adapter_id,endpoint)
        validate_capability(request_json(capability,None,min(5,self.timeout_seconds),method="GET",headers=headers),adapter.adapter_id)
        result=request_json(url,None,self.timeout_seconds,method="GET",headers=headers)
        if result.get("status")=="delivered":
            validate_receipt(result,{"idempotency_key":row["operation_key"],"payload_sha256":row["payload_sha256"],
                "job_id":envelope["job_id"],"artifact_id":envelope["artifact_id"],"decision_id":decision,
                "adapter_id":adapter.adapter_id,"content_sha256":envelope["artifact"]["sha256"]})
        authenticity=receipt_authenticity(result,adapter.adapter_id,endpoint)
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if result.get("status")=="delivered":
                live=c.execute("SELECT state,payload_sha256 FROM ingest_delivery_operation WHERE operation_key=?",(row["operation_key"],)).fetchone()
                if not live or live[0]!="uncertain" or live[1]!=row["payload_sha256"]:
                    raise ValueError("operation_state_changed")
                accept_evidence(c,row["operation_key"],result,authenticity,utc_now())
            outcome=reconcile_receipt(c,row["operation_key"],row["payload_sha256"],result)
            if outcome["state"]=="delivered":
                self._insert_attempt(envelope,adapter_id=adapter.adapter_id,endpoint=endpoint,status="DELIVERED",
                    receipt_id=outcome["receipt_id"],response={"reconciled":True},conn=c)
        return {"schema":"MSC-INGEST-RECEIPT-RECONCILIATION-1.0",**outcome,"direct_dispatch_performed":False}

    def partial_recover(self, job_id, artifact_ids, review):
        if not isinstance(artifact_ids,list) or not 1<=len(artifact_ids)<=100 or any(not isinstance(x,str) or not x or len(x)>128 for x in artifact_ids) or len(set(artifact_ids))!=len(artifact_ids):
            raise ValueError("invalid_partial_recovery_scope")
        results=[]
        for ident in artifact_ids:
            envelope=review.promotion_for_artifact(ident)
            if not envelope or envelope["job_id"]!=job_id:
                results.append({"artifact_id":ident,"state":"excluded","reason":"not_approved_in_scope"})
                continue
            if self.is_delivered(envelope):
                results.append({"artifact_id":ident,"state":"already_delivered","sent":False})
                continue
            decision=envelope["approval"]["decision_id"]
            with self.store.connect() as c:
                row=c.execute("SELECT state,reason_code FROM ingest_delivery_operation WHERE artifact_id=? AND decision_id=?",
                              (ident,decision)).fetchone()
            if not row or row["state"]!="retry_wait":
                results.append({"artifact_id":ident,"state":"excluded","reason":"recovery_not_due_or_reconciliation_required"})
                continue
            try:
                result=self.dispatch(envelope)
            except Exception:
                result={"ok":False,"error":"member_recovery_failed"}
            results.append({"artifact_id":ident,"state":"delivered" if result.get("ok") else "deferred" if result.get("deferred") else "held",
                            "reason":result.get("error"),"deduplicated":bool(result.get("deduplicated"))})
        return {"schema":"MSC-INGEST-PARTIAL-RECOVERY-1.0","job_id":job_id,"items":results,
                "requested":len(artifact_ids),"unrequested_siblings_dispatched":False}

    def dispatch(self, envelope: dict[str, Any]) -> dict[str, Any]:
        prior = self._already_delivered(envelope)
        if prior:
            with self.store.connect() as c:
                evidence=c.execute("""SELECT 1 FROM ingest_handoff_receipt_evidence e JOIN ingest_delivery_operation o
                    ON o.operation_key=e.operation_key WHERE o.artifact_id=? AND o.decision_id=?
                    AND o.envelope_sha256=? AND o.state='delivered' AND e.receipt_id=o.receipt_id AND e.receipt_id=?
                    AND e.payload_sha256=o.payload_sha256 AND e.destination_key=o.destination_key""",
                    (envelope.get("artifact_id"),(envelope.get("approval") or {}).get("decision_id"),self.envelope_sha256(envelope),prior["receipt_id"])).fetchone()
            if not evidence:
                return {"ok":False,"error":"legacy_receipt_requires_reconciliation","deduplicated":True}
            return {"ok": True, "deduplicated": True, "delivery": prior}
        # Caller-supplied envelope must be the current owner-approved snapshot.
        from msc_ingest_review import IngestReview
        current_envelope=IngestReview(self.store,reconcile_existing=False).promotion_for_artifact(envelope.get("artifact_id"))
        if not current_envelope or self.envelope_sha256(current_envelope)!=self.envelope_sha256(envelope):
            return {"ok":False,"error":"current_approval_envelope_changed"}

        try:
            adapter, problems = self.validate_envelope(envelope)
        except ValueError as exc:
            attempt = self._insert_attempt(
                envelope,
                adapter_id=None,
                endpoint=None,
                status="VALIDATION_FAILED",
                error=str(exc),
            )
            return {"ok": False, "delivery": attempt, "error": str(exc)}

        endpoint = self._endpoint_for(adapter)
        if problems:
            attempt = self._insert_attempt(
                envelope,
                adapter_id=adapter.adapter_id,
                endpoint=endpoint,
                status="VALIDATION_FAILED",
                error="; ".join(problems),
            )
            return {"ok": False, "delivery": attempt, "error": "; ".join(problems)}
        if not endpoint:
            error = self._configuration_error(adapter)
            attempt = self._insert_attempt(
                envelope,
                adapter_id=adapter.adapter_id,
                endpoint=None,
                status="BLOCKED_NOT_CONFIGURED",
                error=error,
            )
            return {"ok": False, "delivery": attempt, "error": error}

        artifact = envelope.get("artifact") or {}
        try:
            if not artifact.get("staged_path"):
                raise SourceIntegrityError("staged_file_missing")
            staged_path=Path(artifact["staged_path"])
            receipt,raw=inspect_source(staged_path,artifact.get("sha256"),
                expected_size=artifact.get("size_bytes"),capture_limit=self.max_inline_bytes)
            digest=receipt["sha256"]
        except SourceIntegrityError as exc:
            error=exc.code
            if error!="inline_size_limit" and envelope.get("artifact_id"):
                self.store.hold_source_integrity(envelope["artifact_id"],expected_sha256=artifact.get("sha256"),code=error,expected_staged_path=artifact.get("staged_path"))
            attempt=self._insert_attempt(envelope,adapter_id=adapter.adapter_id,endpoint=endpoint,status="FAILED",error=error)
            return {"ok":False,"delivery":attempt,"error":error}

        decision_id = (envelope.get("approval") or {}).get("decision_id")
        envelope_hash = self.envelope_sha256(envelope)
        stable_envelope=dict(envelope)
        stable_envelope.pop("adapter",None)
        payload = {
            "schema": "MSC-INGEST-DELIVERY-1.0",
            "idempotency_key": (
                f"msc-ingest:{decision_id}:{envelope.get('artifact_id')}:{envelope_hash[:24]}"
            ),
            "adapter_id": adapter.adapter_id,
            "promotion": stable_envelope,
            "content": {
                "encoding": "base64",
                "size_bytes": len(raw),
                "sha256": digest,
                "data": base64.b64encode(raw).decode("ascii"),
            },
        }

        key=payload["idempotency_key"]
        ph=payload_sha(payload)
        expected_identity=identity(payload,ph)
        dest=destination_key(adapter.adapter_id,endpoint)
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            # Current approval and source gate, not merely caller-supplied envelope.
            current=c.execute("""SELECT a.status,a.sha256,a.staged_path,j.status AS job_status,
                (SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1) AS latest_decision,
                EXISTS(SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id) AS held
                FROM artifacts a JOIN jobs j ON j.id=a.job_id WHERE a.id=? AND a.job_id=?""",
                (envelope.get("artifact_id"),envelope.get("job_id"))).fetchone()
            if not current or current["status"]!="APPROVED" or current["job_status"] in {"FAILED","PROCESSING","REJECTED","SUPERSEDED"} or current["held"] or current["latest_decision"]!=decision_id or current["sha256"]!=digest or current["staged_path"]!=artifact["staged_path"]:
                return {"ok":False,"error":"current_approval_or_source_changed"}
            if c.execute("SELECT 1 FROM ingest_operator_hold WHERE artifact_id=?",(envelope["artifact_id"],)).fetchone():
                return {"ok":False,"error":"operator_recovery_hold"}
            workflow=c.execute("SELECT work_state FROM artifact_workflow WHERE artifact_id=?",(envelope["artifact_id"],)).fetchone()
            if workflow and workflow[0] not in {"active","completed"}:
                return {"ok":False,"error":"workflow_stopped"}
            # A new approval cannot silently escape a prior uncertain or delivered operation.
            if c.execute("""SELECT 1 FROM ingest_delivery_operation WHERE artifact_id=? AND decision_id<>?
                AND (state IN ('in_flight','uncertain','delivered') OR reason_code='remote_same_key_retry_safe'
                    OR EXISTS(SELECT 1 FROM ingest_delivery_operation_event e WHERE e.operation_key=ingest_delivery_operation.operation_key
                              AND e.reason_code='remote_same_key_retry_safe')) LIMIT 1""",
                (envelope["artifact_id"],decision_id)).fetchone():
                return {"ok":False,"error":"prior_delivery_requires_reconciliation"}
            # Legacy ambiguous attempt/claim cannot be blindly adopted.
            existing=c.execute("SELECT 1 FROM ingest_delivery_operation WHERE artifact_id=? AND decision_id=?",(envelope.get("artifact_id"),decision_id)).fetchone()
            if not existing and c.execute("""SELECT 1 FROM delivery_attempts WHERE artifact_id=? AND status IN ('FAILED','DELIVERED')
                    UNION ALL SELECT 1 FROM delivery_claims WHERE artifact_id=? LIMIT 1""",
                    (envelope.get("artifact_id"),envelope.get("artifact_id"))).fetchone():
                return {"ok":False,"error":"legacy_delivery_requires_reconciliation"}
            claim=reserve(c,key=key,artifact_id=envelope["artifact_id"],decision_id=decision_id,
                envelope_hash=envelope_hash,payload_hash=ph,dest=dest,lease_seconds=int(self.timeout_seconds*4)+30)
        if claim["state"]=="delivered":
            # Operation ledger is authoritative for the exact same payload;
            # rebuild the compatibility receipt only if missing.
            prior=self._already_delivered(envelope)
            if not prior:
                with self.store.connect() as c:
                    evidence=c.execute("SELECT receipt_id FROM ingest_handoff_receipt_evidence WHERE operation_key=?",(key,)).fetchone()
                if not evidence or evidence[0]!=claim["receipt_id"]:
                    return {"ok":False,"error":"legacy_receipt_requires_reconciliation"}
                prior=self._insert_attempt(envelope,adapter_id=adapter.adapter_id,endpoint=endpoint,
                    status="DELIVERED",receipt_id=claim["receipt_id"])
            return {"ok":True,"deduplicated":True,"delivery":prior}
        if claim["state"]!="claimed":
            return {"ok":False,"deferred":claim["state"]=="deferred","error":claim["reason"],
                    "retryable":claim["state"]=="deferred","due_at":claim.get("due_at")}
        response=None
        receipt_id=None
        authenticity=None
        code="unknown_delivery_outcome"
        delay=None
        try:
            # Capability exchange is read-only; no content goes out until
            # the explicitly configured owner contract has authenticated.
            try:
                capability,headers=configured_contract(adapter.adapter_id,endpoint)
                result=request_json(capability,None,min(5,self.timeout_seconds),method="GET",headers=headers)
                validate_capability(result,adapter.adapter_id)
            except DeliveryFailure as exc:
                raise DeliveryFailure("unauthorized" if exc.code=="unauthorized" else "destination_health_unavailable") from None
            except ValueError:
                raise DeliveryFailure("destination_contract_unsupported") from None
            with self.store.connect() as c:
                c.execute("BEGIN IMMEDIATE")
                if not heartbeat(c,key,claim["token"]):
                    return {"ok":False,"error":"delivery_lease_lost"}
            if claim.get("half_open"):
                self._probe_half_open(adapter,endpoint)
            with self.store.connect() as c:
                c.execute("BEGIN IMMEDIATE")
                gate=c.execute("""SELECT a.status,a.sha256,a.staged_path,j.status,w.work_state,
                    (SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)
                    FROM artifacts a JOIN jobs j ON j.id=a.job_id LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
                    WHERE a.id=? AND a.job_id=?
                    AND NOT EXISTS(SELECT 1 FROM ingest_operator_hold h WHERE h.artifact_id=a.id)
                    AND NOT EXISTS(SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id)""",
                    (envelope["artifact_id"],envelope["job_id"])).fetchone()
                if not gate or gate[0]!="APPROVED" or gate[1]!=digest or gate[2]!=artifact["staged_path"] or gate[3] in {"FAILED","PROCESSING","REJECTED","SUPERSEDED"} or gate[4] not in {"active","completed"} or gate[5]!=decision_id:
                    raise DeliveryFailure("approval_changed_before_send")
                if not begin_send(c,key,claim["token"]):
                    return {"ok":False,"error":"delivery_lease_lost"}
            response=(self.transport(endpoint,payload,self.timeout_seconds) if self._custom_transport
                      else request_json(endpoint,payload,self.timeout_seconds,headers={**headers,"X-MSC-Handoff-Trace":hashlib.sha256(key.encode()).hexdigest()}))
            try:
                candidate=validate_receipt(response,expected_identity)
                authenticity=receipt_authenticity(response,adapter.adapter_id,endpoint)
                receipt_id=candidate
            except ValueError as exc:
                receipt_id=None
                code=str(exc) if str(exc) in {"legacy_or_unsupported_receipt_schema","receipt_identity_mismatch","receipt_signature_invalid","receipt_signature_missing","receipt_scope_conflict"} else "invalid_receipt"
                raise DeliveryFailure(code) from None
            code="delivered"
        except DeliveryFailure as exc:
            code,delay=exc.code,exc.delay
        except Exception:
            pass
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            # Receipt, operation state and compatibility attempt commit together.
            ack_now=datetime.now(timezone.utc)
            if receipt_id:
                live=c.execute("""SELECT 1 FROM ingest_delivery_operation o JOIN ingest_delivery_lease_phase p
                    ON p.operation_key=o.operation_key AND p.token=o.token
                    WHERE o.operation_key=? AND o.token=? AND o.state='in_flight' AND p.phase='dispatched'
                    AND julianday(o.expires_at)>julianday(?)""",(key,claim["token"],ack_now.isoformat(timespec="seconds"))).fetchone()
                if not live:
                    record_diagnostic(c,key,response,"stale_worker_receipt",utc_now())
                    return {"ok":False,"error":"delivery_acknowledgement_ignored"}
                accept_evidence(c,key,response,authenticity,utc_now())
            outcome=finish(c,key,claim["token"],code=code,receipt_id=receipt_id,delay=delay,now=ack_now)
            if outcome["state"]=="ignored":
                if receipt_id:
                    raise ValueError("receipt_lease_changed")
                if response is not None:
                    record_diagnostic(c,key,response,"stale_worker_receipt",utc_now())
                return {"ok":False,"error":"delivery_acknowledgement_ignored"}
            if not receipt_id and response is not None:
                record_diagnostic(c,key,response,code,utc_now())
            attempt=self._insert_attempt(envelope,adapter_id=adapter.adapter_id,endpoint=endpoint,
                status="DELIVERED" if receipt_id else "FAILED",receipt_id=receipt_id,
                error=None if receipt_id else code,response={"verified":True,"authenticity":authenticity} if receipt_id else None,conn=c)
        self.store.event(job_id=envelope["job_id"],artifact_id=envelope["artifact_id"],
            event_type="ARTIFACT_DELIVERED" if receipt_id else "ARTIFACT_DELIVERY_FAILED",
            detail={"adapter_id":adapter.adapter_id,"reason_code":code,"attempt_id":attempt.get("attempt_id")})
        return {"ok":bool(receipt_id),"deduplicated":False,"delivery":attempt,
                "error":None if receipt_id else code,"retryable":outcome["state"]=="retry_wait","due_at":outcome.get("due_at")}
