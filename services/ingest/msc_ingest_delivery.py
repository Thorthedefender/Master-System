from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from msc_ingest_store import IngestStore, utc_now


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
    route = str(approval.get("effective_route") or "").strip().lower().lstrip("/")

    # Calibration is intentionally domain-first so a reroute cannot turn a
    # calibration candidate into a controlling or unrelated destination.
    if domain == "calibration":
        spec = next(x for x in ADAPTERS if x.adapter_id == "calibration-candidate-registry")
        if not route.startswith("calibration/candidates/"):
            raise ValueError("calibration artifacts must remain under calibration/candidates/")
        return spec

    # Explicit route overrides can select a known safe adapter. Unknown routes
    # fail closed rather than falling through to a generic writer.
    for spec in ADAPTERS:
        if any(route.startswith(prefix) for prefix in spec.route_prefixes):
            return spec

    for spec in ADAPTERS:
        if domain in spec.domains:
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
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    request = Request(
        url,
        data=raw,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urlopen(request, timeout=timeout) as response:
        body = response.read(1_048_577)
        if len(body) > 1_048_576:
            raise ValueError("destination response exceeds 1 MiB")
        if not body:
            return {}
        result = json.loads(body.decode("utf-8"))
        if not isinstance(result, dict):
            raise ValueError("destination response must be a JSON object")
        return result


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
                """
            )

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
    ) -> dict[str, Any]:
        attempt_id = "del_" + uuid.uuid4().hex
        created_at = utc_now()
        finished_at = utc_now() if finished else None
        with self.store.connect() as c:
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

    def validate(self, envelope: dict[str, Any]) -> dict[str, Any]:
        try:
            adapter, problems = validate_envelope(envelope)
        except ValueError as exc:
            attempt = self._insert_attempt(
                envelope,
                adapter_id=None,
                endpoint=None,
                status="VALIDATION_FAILED",
                error=str(exc),
            )
            return {"ok": False, "validation": attempt, "problems": [str(exc)]}

        endpoint = _configured_endpoint(adapter)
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
        error = None if endpoint else f"{adapter.env_var} is not configured"
        attempt = self._insert_attempt(
            envelope,
            adapter_id=adapter.adapter_id,
            endpoint=endpoint,
            status=status,
            error=error,
        )
        return {
            "ok": bool(endpoint),
            "adapter": asdict(adapter),
            "configured": bool(endpoint),
            "validation": attempt,
            "problems": [] if endpoint else [error],
        }

    def dispatch(self, envelope: dict[str, Any]) -> dict[str, Any]:
        prior = self._already_delivered(envelope)
        if prior:
            return {"ok": True, "deduplicated": True, "delivery": prior}

        try:
            adapter, problems = validate_envelope(envelope)
        except ValueError as exc:
            attempt = self._insert_attempt(
                envelope,
                adapter_id=None,
                endpoint=None,
                status="VALIDATION_FAILED",
                error=str(exc),
            )
            return {"ok": False, "delivery": attempt, "error": str(exc)}

        endpoint = _configured_endpoint(adapter)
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
            error = f"{adapter.env_var} is not configured"
            attempt = self._insert_attempt(
                envelope,
                adapter_id=adapter.adapter_id,
                endpoint=None,
                status="BLOCKED_NOT_CONFIGURED",
                error=error,
            )
            return {"ok": False, "delivery": attempt, "error": error}

        artifact = envelope.get("artifact") or {}
        staged_path = Path(str(artifact.get("staged_path") or ""))
        try:
            size = staged_path.stat().st_size
        except OSError as exc:
            error = f"staged artifact is unavailable: {exc}"
            attempt = self._insert_attempt(
                envelope,
                adapter_id=adapter.adapter_id,
                endpoint=endpoint,
                status="FAILED",
                error=error,
            )
            return {"ok": False, "delivery": attempt, "error": error}

        if size > self.max_inline_bytes:
            error = (
                f"artifact size {size} exceeds inline delivery limit "
                f"{self.max_inline_bytes}; streaming adapter required"
            )
            attempt = self._insert_attempt(
                envelope,
                adapter_id=adapter.adapter_id,
                endpoint=endpoint,
                status="FAILED",
                error=error,
            )
            return {"ok": False, "delivery": attempt, "error": error}

        raw = staged_path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != artifact.get("sha256"):
            error = "staged artifact SHA-256 no longer matches promotion envelope"
            attempt = self._insert_attempt(
                envelope,
                adapter_id=adapter.adapter_id,
                endpoint=endpoint,
                status="FAILED",
                error=error,
            )
            return {"ok": False, "delivery": attempt, "error": error}

        decision_id = (envelope.get("approval") or {}).get("decision_id")
        envelope_hash = self.envelope_sha256(envelope)
        payload = {
            "schema": "MSC-INGEST-DELIVERY-1.0",
            "idempotency_key": (
                f"msc-ingest:{decision_id}:{envelope.get('artifact_id')}:{envelope_hash[:24]}"
            ),
            "adapter_id": adapter.adapter_id,
            "promotion": envelope,
            "content": {
                "encoding": "base64",
                "size_bytes": len(raw),
                "sha256": digest,
                "data": base64.b64encode(raw).decode("ascii"),
            },
        }

        try:
            response = self.transport(endpoint, payload, self.timeout_seconds)
            receipt_id = response.get("receipt_id") or response.get("id")
            if not receipt_id:
                raise ValueError("destination returned no receipt_id or id")
        except Exception as exc:
            error = str(exc)
            attempt = self._insert_attempt(
                envelope,
                adapter_id=adapter.adapter_id,
                endpoint=endpoint,
                status="FAILED",
                error=error,
            )
            self.store.event(
                job_id=envelope.get("job_id"),
                artifact_id=envelope.get("artifact_id"),
                event_type="ARTIFACT_DELIVERY_FAILED",
                detail={"adapter_id": adapter.adapter_id, "error": error},
            )
            return {"ok": False, "delivery": attempt, "error": error}

        attempt = self._insert_attempt(
            envelope,
            adapter_id=adapter.adapter_id,
            endpoint=endpoint,
            status="DELIVERED",
            receipt_id=str(receipt_id),
            response=response,
        )
        self.store.event(
            job_id=envelope.get("job_id"),
            artifact_id=envelope.get("artifact_id"),
            event_type="ARTIFACT_DELIVERED",
            detail={
                "adapter_id": adapter.adapter_id,
                "attempt_id": attempt.get("attempt_id"),
                "receipt_id": str(receipt_id),
            },
        )
        return {"ok": True, "deduplicated": False, "delivery": attempt}
