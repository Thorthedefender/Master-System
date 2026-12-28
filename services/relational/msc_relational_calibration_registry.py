"""Versioned calibration registry for MSC Relational Calibration.

Calibration profiles are relation-specific data. The simulator is generic.
Simulation output is persisted as model output only and never becomes evidence,
gate state, consent state, or an automatic calibration promotion.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from services.relational.msc_relational_simulator import (
    require_no_legacy_v3_run_calibration, require_no_v31_dual_calibration,
)
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_naughty_test_dependency_resolver import (
    NaughtyTestDependencyResolver,
)
from services.relational.msc_naughty_test_seeded_monte_carlo import (
    NaughtyTestSeededMonteCarloEngine,
)
from services.relational.msc_naughty_test_million_run import (
    NaughtyTestMillionRunEngine,
)
from services.relational.msc_naughty_test_s_lattice import (
    NaughtyTestSLatticeEngine,
)
from services.relational.msc_naughty_test_r_rung_distribution import (
    NaughtyTestRRungDistributionEngine,
)
from services.relational.msc_naughty_test_s_rung_distribution import (
    NaughtyTestSRungDistributionEngine,
)
from services.relational.msc_naughty_test_controller_initiator_metrics import (
    NaughtyTestControllerInitiatorMetricsEngine,
)
from services.relational.msc_naughty_test_convergence_check import (
    NaughtyTestConvergenceCheckEngine,
)
from services.relational.msc_naughty_test_zero_mutation_receipt import (
    NaughtyTestZeroMutationReceiptEngine,
)
from services.relational.msc_hydraulic_pressure import (
    HydraulicPressureEngine,
)
from services.relational.msc_hydraulic_diameter import (
    HydraulicDiameterEngine,
)
from services.relational.msc_hydraulic_strength import (
    HydraulicStrengthEngine,
)
from services.relational.msc_hydraulic_qualified_flow import (
    HydraulicQualifiedFlowEngine,
)
from services.relational.msc_hydraulic_uncertainty_envelope import (
    HydraulicUncertaintyEnvelopeEngine,
)


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


class RelationalCalibrationRegistry:
    def __init__(
        self,
        store: RelationalCalibrationStore,
        *,
        dependency_resolver: NaughtyTestDependencyResolver | None = None,
        seeded_monte_carlo: NaughtyTestSeededMonteCarloEngine | None = None,
        million_run: NaughtyTestMillionRunEngine | None = None,
        s_lattice: NaughtyTestSLatticeEngine | None = None,
        r_rung_distribution: NaughtyTestRRungDistributionEngine | None = None,
        s_rung_distribution: NaughtyTestSRungDistributionEngine | None = None,
        controller_initiator_metrics: NaughtyTestControllerInitiatorMetricsEngine | None = None,
        convergence_check: NaughtyTestConvergenceCheckEngine | None = None,
        zero_mutation_receipt: NaughtyTestZeroMutationReceiptEngine | None = None,
        hydraulic_pressure: HydraulicPressureEngine | None = None,
        hydraulic_diameter: HydraulicDiameterEngine | None = None,
        hydraulic_strength: HydraulicStrengthEngine | None = None,
        hydraulic_qualified_flow: HydraulicQualifiedFlowEngine | None = None,
        hydraulic_uncertainty_envelope: HydraulicUncertaintyEnvelopeEngine | None = None,
    ):
        self.store = store
        self._init_tables()
        self.dependency_resolver = (
            dependency_resolver
            if dependency_resolver is not None
            else NaughtyTestDependencyResolver(store)
        )
        self.seeded_monte_carlo = (
            seeded_monte_carlo
            if seeded_monte_carlo is not None
            else NaughtyTestSeededMonteCarloEngine(
                store,
                dependency_resolver=self.dependency_resolver,
            )
        )
        self.million_run = (
            million_run
            if million_run is not None
            else NaughtyTestMillionRunEngine(
                store,
                seeded_monte_carlo=self.seeded_monte_carlo,
            )
        )
        self.s_lattice = (
            s_lattice
            if s_lattice is not None
            else NaughtyTestSLatticeEngine(
                store,
                seeded_monte_carlo=self.seeded_monte_carlo,
            )
        )
        self.r_rung_distribution = (
            r_rung_distribution
            if r_rung_distribution is not None
            else NaughtyTestRRungDistributionEngine(
                store,
                seeded_monte_carlo=self.seeded_monte_carlo,
            )
        )
        self.s_rung_distribution = (
            s_rung_distribution
            if s_rung_distribution is not None
            else NaughtyTestSRungDistributionEngine(
                store,
                seeded_monte_carlo=self.seeded_monte_carlo,
            )
        )
        self.controller_initiator_metrics = (
            controller_initiator_metrics
            if controller_initiator_metrics is not None
            else NaughtyTestControllerInitiatorMetricsEngine(
                store,
                seeded_monte_carlo=self.seeded_monte_carlo,
            )
        )
        self.convergence_check = (
            convergence_check
            if convergence_check is not None
            else NaughtyTestConvergenceCheckEngine(
                store,
                seeded_monte_carlo=self.seeded_monte_carlo,
            )
        )
        self.zero_mutation_receipt = (
            zero_mutation_receipt
            if zero_mutation_receipt is not None
            else NaughtyTestZeroMutationReceiptEngine(
                store,
                seeded_monte_carlo=self.seeded_monte_carlo,
            )
        )
        self.hydraulic_pressure = (
            hydraulic_pressure
            if hydraulic_pressure is not None
            else HydraulicPressureEngine(store)
        )
        self.hydraulic_diameter = (
            hydraulic_diameter
            if hydraulic_diameter is not None
            else HydraulicDiameterEngine(store)
        )
        self.hydraulic_strength = (
            hydraulic_strength
            if hydraulic_strength is not None
            else HydraulicStrengthEngine(store)
        )
        self.hydraulic_qualified_flow = (
            hydraulic_qualified_flow
            if hydraulic_qualified_flow is not None
            else HydraulicQualifiedFlowEngine(store)
        )
        self.hydraulic_uncertainty_envelope = (
            hydraulic_uncertainty_envelope
            if hydraulic_uncertainty_envelope is not None
            else HydraulicUncertaintyEnvelopeEngine(store)
        )

    def _init_tables(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relational_calibration_profiles (
                    profile_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    evidence_horizon_sequence INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    promoted_at TEXT,
                    UNIQUE(relation_id,version)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calibration_profile_current
                    ON relational_calibration_profiles(relation_id,status,created_at DESC);

                CREATE TABLE IF NOT EXISTS relational_calibration_source_lineage (
                    lineage_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    source_status TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    source_horizon TEXT NOT NULL,
                    legacy_promoted INTEGER NOT NULL,
                    runnable_profile_created INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,source_ref,source_revision_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calibration_source_lineage
                    ON relational_calibration_source_lineage(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_simulation_runs (
                    simulation_run_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    evidence_horizon_sequence INTEGER NOT NULL,
                    evidence_fingerprint TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    simulation_count INTEGER NOT NULL,
                    release_valid INTEGER NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_sim_runs
                    ON relational_simulation_runs(relation_id,created_at DESC);
                """
            )

    @staticmethod
    def _validate_lattice(items: list[dict[str, Any]], prefix: str) -> None:
        if not isinstance(items, list) or len(items) != 10:
            raise ValueError(f"{prefix} lattice must contain exactly 10 rung priors")
        lows, centers, highs = [], [], []
        for index, item in enumerate(items, start=1):
            if str(item.get("level") or "") != f"{prefix}{index}":
                raise ValueError(f"{prefix} lattice must be ordered {prefix}1..{prefix}10")
            low = float(item["low"])
            central = float(item["central"])
            high = float(item["high"])
            if not 0 <= low <= central <= high <= 1:
                raise ValueError(f"{prefix}{index} prior is invalid")
            lows.append(low)
            centers.append(central)
            highs.append(high)
        for label, values in (("low", lows), ("central", centers), ("high", highs)):
            if values != sorted(values):
                raise ValueError(f"{prefix} lattice {label} values must be monotonic")

    def _validate_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("calibration payload must be an object")
        normalized = dict(payload)
        s_lattice = normalized.get("s_lattice")
        if not isinstance(s_lattice, list):
            raise ValueError("relation-specific s_lattice is required")
        self._validate_lattice(s_lattice, "S")
        normalized["s_lattice"] = [dict(item) for item in s_lattice]

        r_lattice = normalized.get("r_lattice")
        if not isinstance(r_lattice, list):
            raise ValueError("relation-specific r_lattice is required")
        self._validate_lattice(r_lattice, "R")
        normalized["r_lattice"] = [dict(item) for item in r_lattice]

        for key in ("initiator_alpha", "driver_alpha"):
            value = normalized.get(key)
            if value is not None:
                if not isinstance(value, dict) or not value:
                    raise ValueError(f"{key} must be a non-empty object")
                if any(float(v) <= 0 for v in value.values()):
                    raise ValueError(f"{key} values must be positive")

        normalized.setdefault("historical_frontiers", {})
        normalized.setdefault("current_frontiers", {})
        normalized.setdefault("gate_snapshot", {})
        for envelope_key in ("r_output_triangular", "s_output_triangular"):
            envelope = normalized.get(envelope_key)
            if not isinstance(envelope, list) or len(envelope) != 3:
                raise ValueError(f"{envelope_key}=[low,mode,high] is required")
            low, mode, high = [float(value) for value in envelope]
            if not 0 <= low <= mode <= high <= 1:
                raise ValueError(
                    f"{envelope_key} must satisfy 0 <= low <= mode <= high <= 1"
                )
            normalized[envelope_key] = [low, mode, high]
        for required in (
            "initiator_alpha",
            "driver_alpha",
            "primary_initiator",
            "mechanics_beta",
        ):
            if required not in normalized:
                raise ValueError(f"{required} is required")
        normalized.setdefault("directionality_evidence", {})
        normalized.setdefault("nt_scenarios", [])
        normalized.setdefault("interpretation", {})
        normalized["simulation_output_is_evidence"] = False
        normalized["simulation_can_promote_profile"] = False
        normalized["consent_is_independent"] = True
        return normalized

    def create_profile(
        self,
        *,
        relation_id: str,
        version: str,
        semantic_schema: str,
        payload: dict[str, Any],
        source_kind: str,
        source_ref: str,
        source_tier: str,
        evidence_horizon_sequence: int,
        actor: str = "owner",
    ) -> dict[str, Any]:
        require_no_legacy_v3_run_calibration(source_ref, provenance=payload)
        require_no_v31_dual_calibration(source_ref, version, semantic_schema, provenance=payload)
        self.store.get_relation(relation_id)
        version = str(version or "").strip()
        semantic_schema = str(semantic_schema or "").strip()
        source_kind = str(source_kind or "").strip()
        source_ref = str(source_ref or "").strip()
        source_tier = str(source_tier or "").strip().lower()
        if not all((version, semantic_schema, source_kind, source_ref, source_tier)):
            raise ValueError("profile identity/provenance fields are required")
        if source_tier not in {"tier1", "tier2", "tier3"}:
            raise ValueError("unsupported source_tier")
        horizon = int(evidence_horizon_sequence)
        if horizon < 0:
            raise ValueError("evidence_horizon_sequence must be >= 0")
        payload = self._validate_payload(payload)
        profile_id = "rel-profile-" + uuid.uuid4().hex
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_calibration_profiles(
                    profile_id,relation_id,version,semantic_schema,status,
                    source_kind,source_ref,source_tier,evidence_horizon_sequence,
                    payload_json,created_at,promoted_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL)
                """,
                (
                    profile_id, relation_id, version, semantic_schema, "candidate",
                    source_kind, source_ref, source_tier, horizon, _json(payload), _now(),
                ),
            )
            self.store._audit(
                c, relation_id, "CALIBRATION_PROFILE_CREATED",
                "calibration_profile", profile_id, actor=actor,
                payload={"version": version, "evidence_horizon_sequence": horizon},
            )
            row = c.execute(
                "SELECT * FROM relational_calibration_profiles WHERE profile_id=?",
                (profile_id,),
            ).fetchone()
        return self._profile(row)

    def promote_profile(self, profile_id: str, *, actor: str = "owner") -> dict[str, Any]:
        with self.store.connect() as c:
            row = c.execute(
                "SELECT * FROM relational_calibration_profiles WHERE profile_id=?",
                (profile_id,),
            ).fetchone()
            if row is None:
                raise KeyError(profile_id)
            require_no_legacy_v3_run_calibration(row["source_ref"], provenance=_decode(row["payload_json"], {}))
            require_no_v31_dual_calibration(row["source_ref"], row["version"], row["semantic_schema"], provenance=_decode(row["payload_json"], {}))
            relation_id = str(row["relation_id"])
            c.execute(
                """
                UPDATE relational_calibration_profiles
                SET status='superseded'
                WHERE relation_id=? AND status='promoted' AND profile_id<>?
                """,
                (relation_id, profile_id),
            )
            c.execute(
                """
                UPDATE relational_calibration_profiles
                SET status='promoted',promoted_at=?
                WHERE profile_id=?
                """,
                (_now(), profile_id),
            )
            self.store._audit(
                c, relation_id, "CALIBRATION_PROFILE_PROMOTED",
                "calibration_profile", profile_id, actor=actor,
                payload={"version": row["version"]},
            )
            updated = c.execute(
                "SELECT * FROM relational_calibration_profiles WHERE profile_id=?",
                (profile_id,),
            ).fetchone()
        return self._profile(updated)

    def current_profile(self, relation_id: str) -> dict[str, Any] | None:
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_calibration_profiles
                WHERE relation_id=? AND status='promoted'
                ORDER BY promoted_at DESC,created_at DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
        return self._profile(row) if row is not None else None

    @staticmethod
    def _profile(row) -> dict[str, Any]:
        item = dict(row)
        item["payload"] = _decode(item.pop("payload_json"), {})
        return item

    def register_source_calibration(
        self,
        *,
        relation_id: str,
        version: str,
        semantic_schema: str,
        source_status: str,
        source_kind: str,
        source_ref: str,
        source_revision_id: str,
        source_horizon: str,
        legacy_promoted: bool,
        payload: dict[str, Any],
        actor: str = "owner",
    ) -> dict[str, Any]:
        """Import immutable calibration lineage without creating a runnable profile."""
        self.store.get_relation(relation_id)
        version = str(version or "").strip()
        semantic_schema = str(semantic_schema or "").strip()
        source_status = str(source_status or "").strip()
        source_kind = str(source_kind or "").strip()
        source_ref = str(source_ref or "").strip()
        source_revision_id = str(source_revision_id or "").strip().lower()
        source_horizon = str(source_horizon or "").strip()
        if not all(
            (
                version,
                semantic_schema,
                source_status,
                source_kind,
                source_ref,
                source_revision_id,
                source_horizon,
            )
        ):
            raise ValueError("source calibration identity/provenance fields are required")
        if len(source_revision_id) != 64:
            raise ValueError("source_revision_id must be a sha256")
        normalized_payload = dict(payload or {})
        normalized_payload["runnable_profile_created"] = False
        normalized_payload["source_lineage_only"] = True

        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_calibration_source_lineage
                WHERE relation_id=? AND source_ref=? AND source_revision_id=?
                """,
                (relation_id, source_ref, source_revision_id),
            ).fetchone()
            if row is not None:
                item = self._source_calibration(row)
                item["deduplicated"] = True
                return item

            lineage_id = "rel-cal-source-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO relational_calibration_source_lineage(
                    lineage_id,relation_id,version,semantic_schema,
                    source_status,source_kind,source_ref,source_revision_id,
                    source_horizon,legacy_promoted,runnable_profile_created,
                    payload_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    lineage_id,
                    relation_id,
                    version,
                    semantic_schema,
                    source_status,
                    source_kind,
                    source_ref,
                    source_revision_id,
                    source_horizon,
                    int(bool(legacy_promoted)),
                    0,
                    _json(normalized_payload),
                    _now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "CALIBRATION_SOURCE_LINEAGE_IMPORTED",
                "calibration_source_lineage",
                lineage_id,
                actor=actor,
                payload={
                    "version": version,
                    "legacy_promoted": bool(legacy_promoted),
                    "runnable_profile_created": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_calibration_source_lineage
                WHERE lineage_id=?
                """,
                (lineage_id,),
            ).fetchone()
        item = self._source_calibration(row)
        item["deduplicated"] = False
        return item

    @staticmethod
    def _source_calibration(row) -> dict[str, Any]:
        item = dict(row)
        item["legacy_promoted"] = bool(item["legacy_promoted"])
        item["runnable_profile_created"] = bool(
            item["runnable_profile_created"]
        )
        item["payload"] = _decode(item.pop("payload_json"), {})
        return item

    def source_calibrations(
        self,
        relation_id: str,
        *,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM relational_calibration_source_lineage
                WHERE relation_id=? ORDER BY created_at DESC LIMIT ?
                """,
                (relation_id, max(1, min(100, int(limit)))),
            ).fetchall()
        return [self._source_calibration(row) for row in rows]

    def evidence_fingerprint(
        self,
        relation_id: str,
        *,
        through_sequence: int | None = None,
    ) -> dict[str, Any]:
        where = "relation_id=?"
        params: list[Any] = [relation_id]
        if through_sequence is not None:
            where += " AND ingest_sequence<=?"
            params.append(int(through_sequence))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT ingest_sequence,event_id,source_kind,source_ref,
                       source_revision_id,evidence_unit_id,event_time,
                       available_to_engine_at,supersedes_event_id
                FROM evidence_events
                WHERE {where}
                ORDER BY ingest_sequence
                """,
                tuple(params),
            ).fetchall()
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
        raw = _json(anchors).encode("utf-8")
        return {
            "sha256": hashlib.sha256(raw).hexdigest(),
            "event_count": len(anchors),
            "horizon_sequence": (
                max((item["ingest_sequence"] for item in anchors), default=0)
            ),
        }

    def run_simulation(
        self,
        relation_id: str,
        *,
        profile_id: str | None = None,
        simulation_count: int = 1_000_000,
        test_mode: bool = False,
        dependency_request_id: str | None = None,
        monte_carlo_request_id: str | None = None,
        million_run_request_id: str | None = None,
        s_lattice_request_id: str | None = None,
        r_rung_distribution_request_id: str | None = None,
        s_rung_distribution_request_id: str | None = None,
        controller_initiator_metrics_request_id: str | None = None,
        convergence_check_request_id: str | None = None,
        zero_mutation_request_id: str | None = None,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        dependency_receipt = self.dependency_resolver.resolve(
            relation_id=relation_id,
            request_id=(
                str(dependency_request_id or "").strip()
                or "simulation-deps-" + uuid.uuid4().hex
            ),
            profile_id=profile_id,
            note="automatic pre-run CAP-200 dependency resolution",
            actor="simulator",
        )
        if not dependency_receipt["ready_for_simulation"]:
            status = dependency_receipt["dependency_status"]
            if status == "BLOCKED_NO_CURRENT_CALIBRATION_HEAD":
                raise ValueError(
                    "no promoted calibration profile exists; "
                    "CAP-200 dependency resolution blocked"
                )
            raise ValueError(
                "Naughty Test dependency resolution blocked: "
                + status
                + "; missing="
                + ",".join(dependency_receipt["missing_dependencies"])
                + "; incompatible="
                + ",".join(
                    dependency_receipt["incompatible_dependencies"]
                )
            )

        resolved_profile_id = dependency_receipt["profile_id"]
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_calibration_profiles
                WHERE profile_id=? AND relation_id=?
                """,
                (resolved_profile_id, relation_id),
            ).fetchone()
        if row is None:
            raise KeyError(resolved_profile_id)
        profile = self._profile(row)
        evidence = dependency_receipt["source_manifest"]["evidence"]
        fingerprint = {
            "sha256": dependency_receipt["evidence_fingerprint"],
            "event_count": int(evidence["event_count"]),
            "horizon_sequence": int(evidence["horizon_sequence"]),
        }
        cap201_request_id = (
            str(monte_carlo_request_id or "").strip()
            or "simulation-mc-" + dependency_receipt["request_id"]
        )
        million_run_receipt = None
        if test_mode:
            seeded_run = self.seeded_monte_carlo.run(
                relation_id=relation_id,
                request_id=cap201_request_id,
                dependency_receipt_id=dependency_receipt["receipt_id"],
                simulation_count=simulation_count,
                test_mode=True,
                note="automatic CAP-201 seeded Monte Carlo test execution",
                actor="simulator",
            )
        else:
            if int(simulation_count) != 1_000_000:
                raise ValueError(
                    "production full run requires exactly 1000000 draws"
                )
            cap202_request_id = (
                str(million_run_request_id or "").strip()
                or "simulation-1m-" + dependency_receipt["request_id"]
            )
            million_run_receipt = self.million_run.run(
                relation_id=relation_id,
                request_id=cap202_request_id,
                dependency_receipt_id=dependency_receipt["receipt_id"],
                cap201_request_id=cap201_request_id,
                note="automatic CAP-202 one-million production execution",
                actor="simulator",
            )
            seeded_run = million_run_receipt["seeded_monte_carlo"]
        result = seeded_run["result"]
        cap203_request_id = (
            str(s_lattice_request_id or "").strip()
            or "simulation-s-lattice-" + cap201_request_id
        )
        s_lattice_receipt = self.s_lattice.run(
            relation_id=relation_id,
            request_id=cap203_request_id,
            cap201_run_id=seeded_run["run_id"],
            note="automatic CAP-203 full-band S lattice receipt",
            actor="simulator",
        )
        cap204_request_id = (
            str(r_rung_distribution_request_id or "").strip()
            or "simulation-r-distribution-" + cap201_request_id
        )
        r_rung_distribution_receipt = self.r_rung_distribution.run(
            relation_id=relation_id,
            request_id=cap204_request_id,
            cap201_run_id=seeded_run["run_id"],
            note="automatic CAP-204 R rung distribution receipt",
            actor="simulator",
        )
        cap205_request_id = (
            str(s_rung_distribution_request_id or "").strip()
            or "simulation-s-distribution-" + cap201_request_id
        )
        s_rung_distribution_receipt = self.s_rung_distribution.run(
            relation_id=relation_id,
            request_id=cap205_request_id,
            cap201_run_id=seeded_run["run_id"],
            note="automatic CAP-205 S rung distribution receipt",
            actor="simulator",
        )
        cap206_request_id = (
            str(controller_initiator_metrics_request_id or "").strip()
            or "simulation-directionality-" + cap201_request_id
        )
        controller_initiator_metrics_receipt = (
            self.controller_initiator_metrics.run(
                relation_id=relation_id,
                request_id=cap206_request_id,
                cap201_run_id=seeded_run["run_id"],
                note=(
                    "automatic CAP-206 controller/initiator "
                    "simulation metrics receipt"
                ),
                actor="simulator",
            )
        )
        cap207_request_id = (
            str(convergence_check_request_id or "").strip()
            or "simulation-convergence-" + cap201_request_id
        )
        convergence_check_receipt = self.convergence_check.run(
            relation_id=relation_id,
            request_id=cap207_request_id,
            cap201_run_id=seeded_run["run_id"],
            note="automatic CAP-207 simulator convergence receipt",
            actor="simulator",
        )
        cap208_request_id = (
            str(zero_mutation_request_id or "").strip()
            or "simulation-zero-mutation-" + cap201_request_id
        )
        zero_mutation_receipt = self.zero_mutation_receipt.run(
            relation_id=relation_id,
            request_id=cap208_request_id,
            cap201_run_id=seeded_run["run_id"],
            note="automatic CAP-208 simulator zero-mutation receipt",
            actor="simulator",
        )
        simulation_run_id = "rel-sim-" + uuid.uuid4().hex
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_simulation_runs(
                    simulation_run_id,relation_id,profile_id,
                    evidence_horizon_sequence,evidence_fingerprint,seed,
                    simulation_count,release_valid,result_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    simulation_run_id,
                    relation_id,
                    profile["profile_id"],
                    fingerprint["horizon_sequence"],
                    fingerprint["sha256"],
                    int(result["seed"]),
                    int(result["simulation_count_actual"]),
                    int(bool(result["release_valid"])),
                    _json(result),
                    _now(),
                ),
            )
            self.store._audit(
                c, relation_id, "SIMULATION_RUN_RECORDED",
                "simulation_run", simulation_run_id, actor="simulator",
                payload={
                    "profile_id": profile["profile_id"],
                    "release_valid": bool(result["release_valid"]),
                    "simulation_count": int(result["simulation_count_actual"]),
                    "simulation_output_is_evidence": False,
                    "cap201_run_id": seeded_run["run_id"],
                    "cap202_receipt_id": (
                        million_run_receipt["receipt_id"]
                        if million_run_receipt is not None
                        else None
                    ),
                    "cap203_receipt_id": s_lattice_receipt["receipt_id"],
                    "cap204_receipt_id": (
                        r_rung_distribution_receipt["receipt_id"]
                    ),
                    "cap205_receipt_id": (
                        s_rung_distribution_receipt["receipt_id"]
                    ),
                    "cap206_receipt_id": (
                        controller_initiator_metrics_receipt["receipt_id"]
                    ),
                    "cap207_receipt_id": (
                        convergence_check_receipt["receipt_id"]
                    ),
                    "cap208_receipt_id": (
                        zero_mutation_receipt["receipt_id"]
                    ),
                },
            )
        return {
            "ok": True,
            "simulation_run_id": simulation_run_id,
            "dependency_resolution": dependency_receipt,
            "seeded_monte_carlo": seeded_run,
            "million_run_execution": million_run_receipt,
            "s_lattice": s_lattice_receipt,
            "r_rung_distribution": r_rung_distribution_receipt,
            "s_rung_distribution": s_rung_distribution_receipt,
            "controller_initiator_metrics": (
                controller_initiator_metrics_receipt
            ),
            "convergence_check": convergence_check_receipt,
            "zero_mutation_receipt": zero_mutation_receipt,
            "profile": profile,
            "evidence": fingerprint,
            "result": result,
            "mutations": {
                "evidence": False,
                "gates": False,
                "wall": False,
                "profile_promoted": False,
            },
        }

    def simulation_runs(self, relation_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM relational_simulation_runs
                WHERE relation_id=? ORDER BY created_at DESC LIMIT ?
                """,
                (relation_id, max(1, min(100, int(limit)))),
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["release_valid"] = bool(item["release_valid"])
            item["result"] = _decode(item.pop("result_json"), {})
            items.append(item)
        return items
