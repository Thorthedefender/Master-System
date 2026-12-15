"""CAP-200 Naughty Test dependency resolver.

A Naughty Test run must bind to the current compatible simulator inputs before
Monte Carlo execution. The resolver freezes the promoted calibration head,
its evidence horizon/fingerprint, and the required simulator dependency set.

It never executes the simulator, chooses a seed, invents a missing dependency,
or falls back to a candidate/superseded calibration profile.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.relational.msc_relational_simulator import (
    LEGACY_V3_PROTOCOL_ERROR, require_no_legacy_v3_protocol,
    LEGACY_V3_BUILD_ERROR, require_no_legacy_v3_build,
    LEGACY_V3_RUN_CALIBRATION_ERROR, require_no_legacy_v3_run_calibration,
    LEGACY_V3_MANIFEST_ERROR, require_no_legacy_v3_manifest,
    LEGACY_V3_SUPERSESSION_ERROR, require_no_legacy_v3_supersession,
    LEGACY_V3_RECLASSIFICATION_ERROR, require_no_legacy_v3_reclassification,
    V31_PROTOCOL_ERROR, require_no_v31_protocol,
    V31_BUILD_ERROR, require_no_v31_build,
    V31_REPLAY_INTEGRATION_ERROR, require_no_v31_replay_integration,
    V31_EVENT_REGISTRY_ERROR, require_no_v31_event_registry,
    V31_DUAL_CALIBRATION_ERROR, require_no_v31_dual_calibration,
    V31_REPLAY_PREREQUISITE_ERROR, require_no_unverified_v31_replay,
    V31_HISTORICAL_TRANSFER_ERROR, require_no_unverified_v31_historical_transfer,
    V31_SOURCE_GAP_ERROR, require_no_uncensored_source_gap,
    V31_RUN_COUNT_ERROR, require_no_unverified_v31_run_count,
    V31_READINESS_ERROR, require_no_unverified_v31_readiness,
    MULTIDAY_COLOCATION_MODE_ERROR, require_no_multiday_colocation_mode,
)


SCHEMA = "MSC-NAUGHTY-TEST-DEPENDENCY-RESOLVER-1.0"
ERROR = "MSC-NAUGHTY-TEST-DEPENDENCY-RESOLVER-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"

MECHANICS = {
    "observable_response",
    "same_domain_reciprocity",
    "voluntary_sustain",
    "independent_reinitiation",
    "self_generated_escalation",
}
NT_LEVELS = {f"NT{i}" for i in range(8)}
DIRECTIONALITY_KEYS = {
    "raw_current_episode_counts",
    "smoothing_prior",
    "historical_transfer_weight",
    "evidence_status",
}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class NaughtyTestDependencyResolver:
    """Resolve and freeze current compatible heads for CAP-200."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS naughty_test_dependency_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    profile_id TEXT,
                    profile_version TEXT,
                    semantic_schema TEXT,
                    evidence_horizon_sequence INTEGER,
                    evidence_fingerprint TEXT,
                    dependency_status TEXT NOT NULL,
                    ready_for_simulation INTEGER NOT NULL,
                    missing_dependencies_json TEXT NOT NULL,
                    incompatible_dependencies_json TEXT NOT NULL,
                    dependencies_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_nt_dependency_receipts
                    ON naughty_test_dependency_receipts(
                        relation_id,created_at DESC,dependency_status
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-200",
            "audit_unit": "LT-AUDIT-MIG-200",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C08"],
            "owner": "Simulator/Dependency Resolver",
            "work_type": "SIMULATOR",
            "migration_destination": "MSC Simulator Sandbox",
            "input_contract": "CURRENT_COMPATIBLE_HEADS",
            "candidate_profile_fallback_allowed": False,
            "superseded_profile_fallback_allowed": False,
            "stale_explicit_profile_allowed": False,
            "missing_dependency_invented": False,
            "seed_generated_here": False,
            "monte_carlo_executed_here": False,
            "cap_201_seeded_monte_carlo_implemented_here": False,
            "cap_202_million_run_mode_implemented_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "dependency_receipt_is_source_evidence": False,
            "dependency_receipt_moves_formal_state": False,
            "dependency_receipt_mutates_source_state": False,
            "dependency_receipt_mutates_live_state": False,
            "dependency_receipt_mutates_counterpart_state": False,
            "dependency_receipt_mutates_relationship_state": False,
            "dependency_receipt_mutates_relationship_wall": False,
            "dependency_receipt_mutates_gates": False,
            "dependency_receipt_mutates_consent": False,
            "dependency_receipt_mutates_calibration": False,
            "dependency_receipt_promotes_profile": False,
            "dependency_receipt_executes_simulation": False,
            "dependency_receipt_executes_behavior": False,
        }

    @staticmethod
    def _decode(raw: str | None, default: Any) -> Any:
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    def _current_profile(self, relation_id: str) -> dict[str, Any] | None:
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_calibration_profiles
                WHERE relation_id=? AND status='promoted'
                ORDER BY promoted_at DESC,created_at DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["payload"] = self._decode(item.pop("payload_json"), {})
        return item

    def _profile_by_id(
        self,
        relation_id: str,
        profile_id: str,
    ) -> dict[str, Any] | None:
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_calibration_profiles
                WHERE relation_id=? AND profile_id=?
                """,
                (relation_id, profile_id),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["payload"] = self._decode(item.pop("payload_json"), {})
        return item

    def _evidence_fingerprint(
        self,
        relation_id: str,
        through_sequence: int,
    ) -> dict[str, Any]:
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT ingest_sequence,event_id,source_kind,source_ref,
                       source_revision_id,evidence_unit_id,event_time,
                       available_to_engine_at,supersedes_event_id
                FROM evidence_events
                WHERE relation_id=? AND ingest_sequence<=?
                ORDER BY ingest_sequence
                """,
                (relation_id, through_sequence),
            ).fetchall()
            current_row = con.execute(
                """
                SELECT MAX(ingest_sequence) AS max_sequence
                FROM evidence_events WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
        anchors = [
            {
                "ingest_sequence": int(row["ingest_sequence"]),
                "event_id": row["event_id"],
                "source_kind": row["source_kind"],
                "source_ref": row["source_ref"],
                "source_revision_id": row["source_revision_id"],
                "evidence_unit_id": row["evidence_unit_id"],
                "event_time": row["event_time"],
                "available_to_engine_at": row["available_to_engine_at"],
                "supersedes_event_id": row["supersedes_event_id"],
            }
            for row in rows
        ]
        horizon = max(
            (item["ingest_sequence"] for item in anchors),
            default=0,
        )
        return {
            "sha256": hashlib.sha256(
                _json(anchors).encode("utf-8")
            ).hexdigest(),
            "event_count": len(anchors),
            "horizon_sequence": horizon,
            "current_evidence_horizon_sequence": int(
                (current_row["max_sequence"] if current_row else 0) or 0
            ),
        }

    @staticmethod
    def _dependency_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
        keys = (
            "s_lattice",
            "r_lattice",
            "s_output_triangular",
            "r_output_triangular",
            "initiator_alpha",
            "driver_alpha",
            "primary_initiator",
            "mechanics_beta",
            "historical_frontiers",
            "current_frontiers",
            "gate_snapshot",
            "directionality_evidence",
            "nt_scenarios",
        )
        return {key: payload.get(key) for key in keys}

    @classmethod
    def _validate_dependencies(
        cls,
        profile: dict[str, Any],
        evidence: dict[str, Any],
    ) -> tuple[list[str], list[str], dict[str, Any]]:
        payload = profile.get("payload")
        missing: list[str] = []
        incompatible: list[str] = []
        if not isinstance(payload, dict):
            return (
                ["calibration_profile.payload"],
                [],
                {},
            )

        dependencies = cls._dependency_snapshot(payload)
        try:
            require_no_legacy_v3_protocol(provenance=profile)
        except ValueError:
            incompatible.append(LEGACY_V3_PROTOCOL_ERROR)
        try:
            require_no_legacy_v3_build(provenance=profile)
        except ValueError:
            incompatible.append(LEGACY_V3_BUILD_ERROR)
        try:
            require_no_legacy_v3_run_calibration(provenance=profile)
        except ValueError:
            incompatible.append(LEGACY_V3_RUN_CALIBRATION_ERROR)
        try:
            require_no_legacy_v3_manifest(provenance=profile)
        except ValueError:
            incompatible.append(LEGACY_V3_MANIFEST_ERROR)
        try:
            require_no_legacy_v3_supersession(provenance=profile)
        except ValueError:
            incompatible.append(LEGACY_V3_SUPERSESSION_ERROR)
        try:
            require_no_legacy_v3_reclassification(provenance=profile)
        except ValueError:
            incompatible.append(LEGACY_V3_RECLASSIFICATION_ERROR)
        try:
            require_no_v31_protocol(provenance=profile)
        except ValueError:
            incompatible.append(V31_PROTOCOL_ERROR)
        try:
            require_no_v31_build(provenance=profile)
        except ValueError:
            incompatible.append(V31_BUILD_ERROR)
        try:
            require_no_v31_replay_integration(provenance=profile)
        except ValueError:
            incompatible.append(V31_REPLAY_INTEGRATION_ERROR)
        try:
            require_no_v31_event_registry(provenance=profile)
        except ValueError:
            incompatible.append(V31_EVENT_REGISTRY_ERROR)
        try:
            require_no_v31_dual_calibration(provenance=profile)
        except ValueError:
            incompatible.append(V31_DUAL_CALIBRATION_ERROR)
        try:
            require_no_unverified_v31_replay(provenance=profile)
        except ValueError:
            incompatible.append(V31_REPLAY_PREREQUISITE_ERROR)
        try:
            require_no_unverified_v31_historical_transfer(provenance=profile)
        except ValueError:
            incompatible.append(V31_HISTORICAL_TRANSFER_ERROR)
        try:
            require_no_uncensored_source_gap(provenance=profile)
        except ValueError:
            incompatible.append(V31_SOURCE_GAP_ERROR)
        try:
            require_no_unverified_v31_run_count(provenance=profile)
        except ValueError:
            incompatible.append(V31_RUN_COUNT_ERROR)
        try:
            require_no_unverified_v31_readiness(provenance=profile)
        except ValueError:
            incompatible.append(V31_READINESS_ERROR)
        try:
            require_no_multiday_colocation_mode(provenance=profile)
        except ValueError:
            incompatible.append(MULTIDAY_COLOCATION_MODE_ERROR)

        for key in (
            "s_lattice",
            "r_lattice",
            "s_output_triangular",
            "r_output_triangular",
            "initiator_alpha",
            "driver_alpha",
            "primary_initiator",
            "mechanics_beta",
            "historical_frontiers",
            "current_frontiers",
            "gate_snapshot",
            "directionality_evidence",
            "nt_scenarios",
        ):
            if key not in payload or payload.get(key) is None:
                missing.append(key)

        for key, prefix in (("s_lattice", "S"), ("r_lattice", "R")):
            lattice = payload.get(key)
            if lattice is not None:
                if not isinstance(lattice, list) or len(lattice) != 10:
                    incompatible.append(key + ":requires_10_rungs")
                elif [
                    str(item.get("level") or "")
                    for item in lattice
                    if isinstance(item, dict)
                ] != [f"{prefix}{i}" for i in range(1, 11)]:
                    incompatible.append(key + ":requires_ordered_levels")

        for key in ("s_output_triangular", "r_output_triangular"):
            envelope = payload.get(key)
            if envelope is not None:
                if not isinstance(envelope, list) or len(envelope) != 3:
                    incompatible.append(key + ":requires_low_mode_high")
                else:
                    try:
                        low, mode, high = [float(v) for v in envelope]
                        if not 0 <= low <= mode <= high <= 1:
                            incompatible.append(key + ":invalid_range")
                    except (TypeError, ValueError):
                        incompatible.append(key + ":invalid_numeric_values")

        initiator = payload.get("initiator_alpha")
        driver = payload.get("driver_alpha")
        primary = payload.get("primary_initiator")
        for key, value in (
            ("initiator_alpha", initiator),
            ("driver_alpha", driver),
        ):
            if value is not None and (
                not isinstance(value, dict)
                or not value
                or any(
                    isinstance(v, bool)
                    or not isinstance(v, (int, float))
                    or float(v) <= 0
                    for v in value.values()
                )
            ):
                incompatible.append(key + ":requires_positive_weights")
        if (
            primary is not None
            and isinstance(initiator, dict)
            and primary not in initiator
        ):
            incompatible.append(
                "primary_initiator:not_in_initiator_alpha"
            )

        mechanics = payload.get("mechanics_beta")
        if mechanics is not None and (
            not isinstance(mechanics, dict)
            or set(mechanics) != MECHANICS
        ):
            incompatible.append(
                "mechanics_beta:required_mechanics_mismatch"
            )

        for key in ("historical_frontiers", "current_frontiers"):
            value = payload.get(key)
            if value is not None and (
                not isinstance(value, dict) or not value
            ):
                incompatible.append(key + ":requires_nonempty_object")

        gate = payload.get("gate_snapshot")
        if gate is not None and not isinstance(gate, dict):
            incompatible.append("gate_snapshot:requires_object")

        directionality = payload.get("directionality_evidence")
        if directionality is not None:
            if not isinstance(directionality, dict):
                incompatible.append(
                    "directionality_evidence:requires_object"
                )
            else:
                missing_directionality = sorted(
                    DIRECTIONALITY_KEYS - set(directionality)
                )
                for key in missing_directionality:
                    missing.append("directionality_evidence." + key)

        scenarios = payload.get("nt_scenarios")
        if scenarios is not None:
            if not isinstance(scenarios, list):
                incompatible.append("nt_scenarios:requires_list")
            else:
                levels = [
                    str(item.get("level") or "").upper()
                    for item in scenarios
                    if isinstance(item, dict)
                ]
                if set(levels) != NT_LEVELS or len(levels) != 8:
                    incompatible.append(
                        "nt_scenarios:requires_exact_NT0_NT7_axis"
                    )

        profile_horizon = int(
            profile.get("evidence_horizon_sequence") or 0
        )
        current_horizon = int(
            evidence.get("current_evidence_horizon_sequence") or 0
        )
        if profile_horizon < 0:
            incompatible.append(
                "evidence_horizon_sequence:negative"
            )
        if profile_horizon > current_horizon:
            incompatible.append(
                "evidence_horizon_sequence:ahead_of_current_evidence"
            )
        if int(evidence.get("horizon_sequence") or 0) != profile_horizon:
            incompatible.append(
                "evidence_horizon_sequence:fingerprint_horizon_mismatch"
            )

        return sorted(set(missing)), sorted(set(incompatible)), dependencies

    @staticmethod
    def _status(
        *,
        profile: dict[str, Any] | None,
        requested_profile_id: str | None,
        current_profile: dict[str, Any] | None,
        missing: list[str],
        incompatible: list[str],
    ) -> str:
        if requested_profile_id and profile is None:
            return "BLOCKED_UNKNOWN_PROFILE"
        if (
            requested_profile_id
            and profile is not None
            and profile.get("status") == "superseded"
        ):
            # A previously promoted head was replaced; never call it current.
            return "BLOCKED_NOT_CURRENT_PROMOTED_HEAD"
        if (
            requested_profile_id
            and profile is not None
            and profile.get("status") != "promoted"
        ):
            return "BLOCKED_PROFILE_NOT_PROMOTED"
        if current_profile is None:
            return "BLOCKED_NO_CURRENT_CALIBRATION_HEAD"
        if profile is None:
            return "BLOCKED_UNKNOWN_PROFILE"
        if requested_profile_id and (
            requested_profile_id != current_profile["profile_id"]
        ):
            return "BLOCKED_NOT_CURRENT_PROMOTED_HEAD"
        if profile.get("status") != "promoted":
            return "BLOCKED_PROFILE_NOT_PROMOTED"
        if incompatible:
            return "BLOCKED_INCOMPATIBLE_DEPENDENCIES"
        if missing:
            return "BLOCKED_MISSING_DEPENDENCIES"
        return "RESOLVED_CURRENT_COMPATIBLE_HEADS"

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["ready_for_simulation"] = bool(
            item["ready_for_simulation"]
        )
        item["missing_dependencies"] = self._decode(
            item.pop("missing_dependencies_json"),
            [],
        )
        item["incompatible_dependencies"] = self._decode(
            item.pop("incompatible_dependencies_json"),
            [],
        )
        item["dependencies"] = self._decode(
            item.pop("dependencies_json"),
            {},
        )
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Dependency Resolver"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["seed_generated"] = False
        item["monte_carlo_executed"] = False
        item["simulation_run_created"] = False
        return item

    def resolve(
        self,
        *,
        relation_id: str,
        request_id: str,
        profile_id: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        request_id = self._clean(request_id, 300)
        requested_profile_id = self._clean(profile_id, 300) or None
        note = self._clean(note, 8000)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if not request_id:
            raise ValueError(ERROR + ": request_id is required")
        self.store.get_relation(relation_id)

        current_profile = self._current_profile(relation_id)
        if requested_profile_id:
            profile = self._profile_by_id(
                relation_id,
                requested_profile_id,
            )
        else:
            profile = current_profile

        missing: list[str] = []
        incompatible: list[str] = []
        dependencies: dict[str, Any] = {}
        evidence = {
            "sha256": None,
            "event_count": 0,
            "horizon_sequence": None,
            "current_evidence_horizon_sequence": None,
        }
        if profile is not None:
            horizon = int(
                profile.get("evidence_horizon_sequence") or 0
            )
            evidence = self._evidence_fingerprint(
                relation_id,
                horizon,
            )
            (
                missing,
                incompatible,
                dependencies,
            ) = self._validate_dependencies(profile, evidence)

        status = self._status(
            profile=profile,
            requested_profile_id=requested_profile_id,
            current_profile=current_profile,
            missing=missing,
            incompatible=incompatible,
        )
        ready = status == "RESOLVED_CURRENT_COMPATIBLE_HEADS"

        profile_snapshot = None
        if profile is not None:
            profile_snapshot = {
                "profile_id": profile["profile_id"],
                "version": profile["version"],
                "semantic_schema": profile["semantic_schema"],
                "status": profile["status"],
                "source_kind": profile["source_kind"],
                "source_ref": profile["source_ref"],
                "source_tier": profile["source_tier"],
                "evidence_horizon_sequence": int(
                    profile["evidence_horizon_sequence"]
                ),
                "created_at": profile["created_at"],
                "promoted_at": profile["promoted_at"],
            }

        source_manifest = {
            "relation_id": relation_id,
            "request_id": request_id,
            "requested_profile_id": requested_profile_id,
            "current_promoted_profile_id": (
                current_profile["profile_id"]
                if current_profile is not None
                else None
            ),
            "resolved_profile": profile_snapshot,
            "evidence": evidence,
            "dependencies": dependencies,
            "missing_dependencies": missing,
            "incompatible_dependencies": incompatible,
            "dependency_status": status,
            "ready_for_simulation": ready,
            "resolver_contract": {
                "uses_current_compatible_heads": True,
                "candidate_fallback": False,
                "superseded_fallback": False,
                "stale_explicit_profile_fallback": False,
                "missing_dependency_invented": False,
                "seed_generated": False,
                "monte_carlo_executed": False,
            },
            "note": note,
        }
        manifest_hash = _sha(source_manifest)
        fingerprint = _sha(
            {
                "source_manifest_sha256": manifest_hash,
                "metadata": self._metadata(),
            }
        )

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM naughty_test_dependency_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            if existing["receipt_fingerprint"] != fingerprint:
                raise ValueError(
                    ERROR
                    + ": request_id already has a different frozen "
                    + "dependency resolution"
                )
            verification = self.verify_receipt(
                existing["receipt_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing dependency receipt failed readback "
                    + "verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            return existing

        receipt_id = "nt-deps-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO naughty_test_dependency_receipts(
                    receipt_id,relation_id,request_id,profile_id,
                    profile_version,semantic_schema,
                    evidence_horizon_sequence,evidence_fingerprint,
                    dependency_status,ready_for_simulation,
                    missing_dependencies_json,
                    incompatible_dependencies_json,dependencies_json,
                    source_manifest_json,source_manifest_sha256,
                    receipt_fingerprint,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    receipt_id,
                    relation_id,
                    request_id,
                    profile_snapshot["profile_id"]
                    if profile_snapshot else None,
                    profile_snapshot["version"]
                    if profile_snapshot else None,
                    profile_snapshot["semantic_schema"]
                    if profile_snapshot else None,
                    profile_snapshot["evidence_horizon_sequence"]
                    if profile_snapshot else None,
                    evidence["sha256"],
                    status,
                    int(ready),
                    _json(missing),
                    _json(incompatible),
                    _json(dependencies),
                    _json(source_manifest),
                    manifest_hash,
                    fingerprint,
                    note,
                    _now(),
                ),
            )
            self.store._audit(
                con,
                relation_id,
                "NAUGHTY_TEST_DEPENDENCIES_RESOLVED_CAP200",
                "naughty_test_dependency_receipt",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "profile_id": (
                        profile_snapshot["profile_id"]
                        if profile_snapshot else None
                    ),
                    "dependency_status": status,
                    "ready_for_simulation": ready,
                    "missing_dependencies": missing,
                    "incompatible_dependencies": incompatible,
                    "seed_generated": False,
                    "monte_carlo_executed": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM naughty_test_dependency_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        item = self._item(row)
        item["deduplicated"] = False
        item["verification"] = self.verify_receipt(receipt_id)
        return item

    def latest_receipt(
        self,
        relation_id: str,
        *,
        dependency_status: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_receipts(
            relation_id,
            dependency_status=dependency_status,
            limit=1,
        )
        return items[0] if items else None

    def list_receipts(
        self,
        relation_id: str,
        *,
        dependency_status: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        status = self._clean(dependency_status, 120) or None
        limit = max(1, min(500, int(limit)))
        sql = """
            SELECT * FROM naughty_test_dependency_receipts
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if status is not None:
            sql += " AND dependency_status=?"
            params.append(status)
        sql += " ORDER BY created_at DESC,receipt_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def verify_receipt(self, receipt_id: str) -> dict[str, Any]:
        receipt_id = self._clean(receipt_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM naughty_test_dependency_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        if row is None:
            raise KeyError(receipt_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        profile = manifest.get("resolved_profile")
        evidence = manifest.get("evidence") or {}

        checks = {
            "relation_id_mismatch": (
                item["relation_id"],
                manifest.get("relation_id"),
            ),
            "request_id_mismatch": (
                item["request_id"],
                manifest.get("request_id"),
            ),
            "profile_id_mismatch": (
                item["profile_id"],
                profile.get("profile_id") if profile else None,
            ),
            "profile_version_mismatch": (
                item["profile_version"],
                profile.get("version") if profile else None,
            ),
            "semantic_schema_mismatch": (
                item["semantic_schema"],
                profile.get("semantic_schema") if profile else None,
            ),
            "evidence_horizon_sequence_mismatch": (
                item["evidence_horizon_sequence"],
                (
                    profile.get("evidence_horizon_sequence")
                    if profile else None
                ),
            ),
            "evidence_fingerprint_mismatch": (
                item["evidence_fingerprint"],
                evidence.get("sha256"),
            ),
            "dependency_status_mismatch": (
                item["dependency_status"],
                manifest.get("dependency_status"),
            ),
            "ready_for_simulation_mismatch": (
                item["ready_for_simulation"],
                manifest.get("ready_for_simulation"),
            ),
            "missing_dependencies_mismatch": (
                item["missing_dependencies"],
                manifest.get("missing_dependencies"),
            ),
            "incompatible_dependencies_mismatch": (
                item["incompatible_dependencies"],
                manifest.get("incompatible_dependencies"),
            ),
            "dependencies_mismatch": (
                item["dependencies"],
                manifest.get("dependencies"),
            ),
            "note_mismatch": (
                item["note"],
                manifest.get("note"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)

        expected_hash = _sha(manifest)
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": expected_hash,
                "metadata": self._metadata(),
            }
        )
        if expected_fingerprint != item["receipt_fingerprint"]:
            errors.append("receipt_fingerprint_mismatch")

        if item["ready_for_simulation"]:
            if item["dependency_status"] != (
                "RESOLVED_CURRENT_COMPATIBLE_HEADS"
            ):
                errors.append("ready_status_contract_mismatch")
            if (
                item["missing_dependencies"]
                or item["incompatible_dependencies"]
            ):
                errors.append("ready_with_dependency_errors")
            if item["profile_id"]:
                profile_now = self._profile_by_id(
                    item["relation_id"],
                    item["profile_id"],
                )
                if profile_now is None:
                    errors.append("resolved_profile_missing")
                else:
                    frozen_profile = profile or {}
                    immutable_profile_checks = {
                        "profile_version_changed": (
                            profile_now.get("version"),
                            frozen_profile.get("version"),
                        ),
                        "semantic_schema_changed": (
                            profile_now.get("semantic_schema"),
                            frozen_profile.get("semantic_schema"),
                        ),
                        "evidence_horizon_changed": (
                            int(
                                profile_now.get(
                                    "evidence_horizon_sequence"
                                )
                                or 0
                            ),
                            frozen_profile.get(
                                "evidence_horizon_sequence"
                            ),
                        ),
                        "dependency_payload_changed": (
                            self._dependency_snapshot(
                                profile_now.get("payload") or {}
                            ),
                            item["dependencies"],
                        ),
                    }
                    for error, (actual, expected) in (
                        immutable_profile_checks.items()
                    ):
                        if actual != expected:
                            errors.append(error)
        return {
            "ok": not errors,
            "schema": SCHEMA,
            "receipt_id": receipt_id,
            "errors": errors,
        }
