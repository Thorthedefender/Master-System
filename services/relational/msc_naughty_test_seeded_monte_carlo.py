"""CAP-201 Naughty Test seeded Monte Carlo.

CAP-201 executes the generic relational Monte Carlo core from a verified,
frozen CAP-200 dependency receipt. Its seed is deterministic from the frozen
simulation state, independent of request ids, notes, and draw count.

The capability does not define the production one-million-draw release rule;
CAP-202 owns that contract. It also does not independently claim the lattice,
distribution, directionality, convergence, or zero-mutation capabilities that
follow in CAP-203..CAP-208.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.relational.msc_naughty_test_dependency_resolver import (
    NaughtyTestDependencyResolver,
)
from services.relational.msc_relational_simulator import (
    SEED_POLICY,
    evidence_seed,
    run_full_simulation,
    require_no_legacy_v3_build,
    require_no_legacy_v3_protocol,
    require_no_v31_protocol,
    require_no_v31_build,
    require_no_v31_replay_integration,
    require_no_v31_event_registry,
    require_no_v31_dual_calibration,
    require_no_unverified_v31_replay,
    require_no_unverified_v31_historical_transfer,
    require_no_uncensored_source_gap,
    require_no_unverified_v31_run_count,
    require_no_unverified_v31_readiness,
    require_no_multiday_colocation_mode,
)


SCHEMA = "MSC-NAUGHTY-TEST-SEEDED-MONTE-CARLO-1.0"
ERROR = "MSC-NAUGHTY-TEST-SEEDED-MONTE-CARLO-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"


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


class NaughtyTestSeededMonteCarloEngine:
    """Run deterministic Monte Carlo against a frozen CAP-200 state."""

    def __init__(
        self,
        store: Any,
        *,
        dependency_resolver: NaughtyTestDependencyResolver | None = None,
    ) -> None:
        self.store = store
        self.dependency_resolver = (
            dependency_resolver
            if dependency_resolver is not None
            else NaughtyTestDependencyResolver(store)
        )
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS naughty_test_seeded_monte_carlo_runs (
                    run_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    dependency_receipt_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    state_fingerprint_sha256 TEXT NOT NULL,
                    seed_policy TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    simulation_count INTEGER NOT NULL,
                    test_mode INTEGER NOT NULL,
                    result_json TEXT NOT NULL,
                    result_sha256 TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    run_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(dependency_receipt_id)
                        REFERENCES naughty_test_dependency_receipts(receipt_id),
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_nt_seeded_mc_scope
                    ON naughty_test_seeded_monte_carlo_runs(
                        relation_id,created_at DESC,dependency_receipt_id
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-201",
            "audit_unit": "LT-AUDIT-MIG-201",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C08"],
            "owner": "Simulator/Monte Carlo Core",
            "work_type": "SIMULATOR",
            "migration_destination": "MSC Simulator Sandbox",
            "input_contract": "SEED_PLUS_N_PLUS_FROZEN_STATE",
            "seed_policy": SEED_POLICY,
            "seed_source": "FROZEN_CAP200_STATE_FINGERPRINT",
            "seed_depends_on_request_id": False,
            "seed_depends_on_note": False,
            "seed_depends_on_simulation_count": False,
            "seed_user_guessing_allowed": False,
            "cap_202_million_run_mode_implemented_here": False,
            "cap_203_full_band_s_lattice_claimed_here": False,
            "cap_204_r_distribution_claimed_here": False,
            "cap_205_s_distribution_claimed_here": False,
            "cap_206_directionality_metrics_claimed_here": False,
            "cap_207_convergence_claimed_here": False,
            "cap_208_zero_mutation_receipt_claimed_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "monte_carlo_output_is_source_evidence": False,
            "monte_carlo_output_moves_formal_state": False,
            "monte_carlo_output_mutates_source_state": False,
            "monte_carlo_output_mutates_live_state": False,
            "monte_carlo_output_mutates_counterpart_state": False,
            "monte_carlo_output_mutates_relationship_state": False,
            "monte_carlo_output_mutates_relationship_wall": False,
            "monte_carlo_output_mutates_gates": False,
            "monte_carlo_output_mutates_consent": False,
            "monte_carlo_output_mutates_calibration": False,
            "monte_carlo_output_promotes_profile": False,
            "monte_carlo_output_executes_behavior": False,
            "simulation_frequency_is_behavior_probability": False,
            "simulation_frequency_is_consent_probability": False,
        }

    @staticmethod
    def _decode(raw: str | None, default: Any) -> Any:
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    def _dependency_receipt(
        self,
        receipt_id: str,
    ) -> dict[str, Any]:
        receipt_id = self._clean(receipt_id, 300)
        if not receipt_id:
            raise ValueError(
                ERROR + ": dependency_receipt_id is required"
            )
        verification = self.dependency_resolver.verify_receipt(
            receipt_id
        )
        if not verification["ok"]:
            raise ValueError(
                ERROR
                + ": CAP-200 dependency receipt failed verification: "
                + ",".join(verification["errors"])
            )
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
        item["verification"] = verification
        return item

    @staticmethod
    def _state_basis(
        dependency: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "profile_id": dependency["profile_id"],
            "profile_version": dependency["profile_version"],
            "semantic_schema": dependency["semantic_schema"],
            "evidence_horizon_sequence": dependency[
                "evidence_horizon_sequence"
            ],
            "evidence_fingerprint": dependency[
                "evidence_fingerprint"
            ],
            "dependencies": dependency["dependencies"],
        }

    @staticmethod
    def _seed_material(state_fingerprint: str) -> str:
        return (
            "MSC-CAP-201-NAUGHTY-TEST-SEEDED-MONTE-CARLO\n"
            + state_fingerprint
        )

    @classmethod
    def _expected_seed(
        cls,
        state_fingerprint: str,
    ) -> int:
        return evidence_seed(cls._seed_material(state_fingerprint))

    @staticmethod
    def _normalize_count(raw: Any) -> int:
        if isinstance(raw, bool):
            raise ValueError(
                ERROR + ": simulation_count must be a positive integer"
            )
        try:
            value = int(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                ERROR + ": simulation_count must be a positive integer"
            ) from exc
        if value <= 0:
            raise ValueError(
                ERROR + ": simulation_count must be a positive integer"
            )
        return value

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["test_mode"] = bool(item["test_mode"])
        item["result"] = self._decode(
            item.pop("result_json"),
            {},
        )
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Monte Carlo Core"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["profile_promoted"] = False
        item["automatic_behavior_executed"] = False
        return item

    def run(
        self,
        *,
        relation_id: str,
        request_id: str,
        dependency_receipt_id: str,
        simulation_count: int = 1_000_000,
        test_mode: bool = False,
        note: str = "",
        actor: str = "simulator",
    ) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        request_id = self._clean(request_id, 300)
        dependency_receipt_id = self._clean(
            dependency_receipt_id,
            300,
        )
        note = self._clean(note, 8000)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if not request_id:
            raise ValueError(ERROR + ": request_id is required")
        if not dependency_receipt_id:
            raise ValueError(
                ERROR + ": dependency_receipt_id is required"
            )
        self.store.get_relation(relation_id)
        count = self._normalize_count(simulation_count)
        mode = bool(test_mode)

        dependency = self._dependency_receipt(
            dependency_receipt_id
        )
        if dependency["relation_id"] != relation_id:
            raise ValueError(
                ERROR
                + ": dependency receipt belongs to another relation"
            )
        if not dependency["ready_for_simulation"]:
            raise ValueError(
                ERROR
                + ": CAP-200 dependency receipt is not simulation-ready: "
                + dependency["dependency_status"]
            )
        if dependency["dependency_status"] != (
            "RESOLVED_CURRENT_COMPATIBLE_HEADS"
        ):
            raise ValueError(
                ERROR
                + ": CAP-200 receipt does not represent resolved "
                + "compatible heads"
            )

        require_no_legacy_v3_build(provenance=dependency)
        require_no_legacy_v3_protocol(provenance=dependency.get("dependencies"))
        require_no_v31_protocol(provenance=dependency)
        require_no_v31_build(provenance=dependency)
        require_no_v31_replay_integration(provenance=dependency)
        require_no_v31_event_registry(provenance=dependency)
        require_no_v31_dual_calibration(provenance=dependency)
        require_no_unverified_v31_replay(provenance=dependency)
        require_no_unverified_v31_historical_transfer(provenance=dependency)
        require_no_uncensored_source_gap(provenance=dependency)
        require_no_unverified_v31_run_count(provenance=dependency)
        require_no_unverified_v31_readiness(provenance=dependency)
        require_no_multiday_colocation_mode(provenance=dependency)
        state_basis = self._state_basis(dependency)
        state_fingerprint = _sha(state_basis)
        seed_material = self._seed_material(state_fingerprint)
        seed = self._expected_seed(state_fingerprint)

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM naughty_test_seeded_monte_carlo_runs
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            expected_inputs = {
                "dependency_receipt_id": dependency_receipt_id,
                "state_fingerprint_sha256": state_fingerprint,
                "seed": seed,
                "simulation_count": count,
                "test_mode": mode,
                "note": note,
            }
            actual_inputs = {
                key: existing[key]
                for key in expected_inputs
            }
            if actual_inputs != expected_inputs:
                raise ValueError(
                    ERROR
                    + ": request_id already has a different frozen "
                    + "seeded Monte Carlo run"
                )
            verification = self.verify_run(existing["run_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing seeded Monte Carlo run failed "
                    + "readback verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            return existing

        payload = dependency["dependencies"]
        result = run_full_simulation(
            evidence_fingerprint=seed_material,
            s_lattice=payload.get("s_lattice"),
            r_lattice=payload.get("r_lattice"),
            s_output_triangular=payload.get(
                "s_output_triangular"
            ),
            r_output_triangular=payload.get(
                "r_output_triangular"
            ),
            initiator_alpha=payload.get("initiator_alpha"),
            driver_alpha=payload.get("driver_alpha"),
            primary_initiator=payload.get("primary_initiator"),
            mechanics_beta=payload.get("mechanics_beta"),
            historical_frontiers=payload.get(
                "historical_frontiers"
            ),
            current_frontiers=payload.get("current_frontiers"),
            gate_state=payload.get("gate_snapshot"),
            directionality_evidence=payload.get(
                "directionality_evidence"
            ),
            nt_scenarios=payload.get("nt_scenarios"),
            simulation_count=count,
            test_mode=mode,
        )
        if int(result.get("seed")) != seed:
            raise RuntimeError(
                ERROR + ": Monte Carlo seed diverged from CAP-201 seed"
            )
        if result.get("seed_policy") != SEED_POLICY:
            raise RuntimeError(
                ERROR + ": Monte Carlo seed policy diverged"
            )
        if int(result.get("simulation_count_actual") or 0) != count:
            raise RuntimeError(
                ERROR + ": Monte Carlo draw count diverged"
            )

        result_hash = _sha(result)
        source_manifest = {
            "relation_id": relation_id,
            "request_id": request_id,
            "dependency_receipt_id": dependency_receipt_id,
            "dependency_receipt_fingerprint": dependency[
                "receipt_fingerprint"
            ],
            "profile_id": dependency["profile_id"],
            "state_basis": state_basis,
            "state_fingerprint_sha256": state_fingerprint,
            "seed_material_sha256": hashlib.sha256(
                seed_material.encode("utf-8")
            ).hexdigest(),
            "seed_policy": SEED_POLICY,
            "seed": seed,
            "simulation_count": count,
            "test_mode": mode,
            "result_sha256": result_hash,
            "execution_contract": {
                "dependency_receipt_verified": True,
                "frozen_dependency_state_used": True,
                "seed_is_deterministic_from_frozen_state": True,
                "seed_depends_on_request_id": False,
                "seed_depends_on_note": False,
                "seed_depends_on_simulation_count": False,
                "cap_202_release_count_policy_changed": False,
                "simulation_output_is_source_evidence": False,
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

        run_id = "nt-mc-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO naughty_test_seeded_monte_carlo_runs(
                    run_id,relation_id,request_id,dependency_receipt_id,
                    profile_id,state_fingerprint_sha256,seed_policy,seed,
                    simulation_count,test_mode,result_json,result_sha256,
                    source_manifest_json,source_manifest_sha256,
                    run_fingerprint,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    run_id,
                    relation_id,
                    request_id,
                    dependency_receipt_id,
                    dependency["profile_id"],
                    state_fingerprint,
                    SEED_POLICY,
                    seed,
                    count,
                    int(mode),
                    _json(result),
                    result_hash,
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
                "NAUGHTY_TEST_SEEDED_MONTE_CARLO_CAP201",
                "naughty_test_seeded_monte_carlo_run",
                run_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "dependency_receipt_id": dependency_receipt_id,
                    "profile_id": dependency["profile_id"],
                    "state_fingerprint_sha256": state_fingerprint,
                    "seed_policy": SEED_POLICY,
                    "seed": seed,
                    "simulation_count": count,
                    "test_mode": mode,
                    "simulation_output_is_evidence": False,
                    "cap_202_release_count_policy_changed": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM naughty_test_seeded_monte_carlo_runs
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
        item = self._item(row)
        item["deduplicated"] = False
        item["verification"] = self.verify_run(run_id)
        return item

    def latest_run(
        self,
        relation_id: str,
        *,
        dependency_receipt_id: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_runs(
            relation_id,
            dependency_receipt_id=dependency_receipt_id,
            limit=1,
        )
        return items[0] if items else None

    def list_runs(
        self,
        relation_id: str,
        *,
        dependency_receipt_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        dep_id = self._clean(
            dependency_receipt_id,
            300,
        ) or None
        limit = max(1, min(500, int(limit)))
        sql = """
            SELECT * FROM naughty_test_seeded_monte_carlo_runs
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if dep_id is not None:
            sql += " AND dependency_receipt_id=?"
            params.append(dep_id)
        sql += " ORDER BY created_at DESC,run_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def verify_run(self, run_id: str) -> dict[str, Any]:
        run_id = self._clean(run_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM naughty_test_seeded_monte_carlo_runs
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
        if row is None:
            raise KeyError(run_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]

        checks = {
            "relation_id_mismatch": (
                item["relation_id"],
                manifest.get("relation_id"),
            ),
            "request_id_mismatch": (
                item["request_id"],
                manifest.get("request_id"),
            ),
            "dependency_receipt_id_mismatch": (
                item["dependency_receipt_id"],
                manifest.get("dependency_receipt_id"),
            ),
            "profile_id_mismatch": (
                item["profile_id"],
                manifest.get("profile_id"),
            ),
            "state_fingerprint_mismatch": (
                item["state_fingerprint_sha256"],
                manifest.get("state_fingerprint_sha256"),
            ),
            "seed_policy_mismatch": (
                item["seed_policy"],
                manifest.get("seed_policy"),
            ),
            "seed_mismatch": (
                item["seed"],
                manifest.get("seed"),
            ),
            "simulation_count_mismatch": (
                item["simulation_count"],
                manifest.get("simulation_count"),
            ),
            "test_mode_mismatch": (
                item["test_mode"],
                manifest.get("test_mode"),
            ),
            "result_sha256_manifest_mismatch": (
                item["result_sha256"],
                manifest.get("result_sha256"),
            ),
            "note_mismatch": (
                item["note"],
                manifest.get("note"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)

        expected_state_fingerprint = _sha(
            manifest.get("state_basis")
        )
        if (
            expected_state_fingerprint
            != item["state_fingerprint_sha256"]
        ):
            errors.append("state_basis_fingerprint_mismatch")

        seed_material = self._seed_material(
            expected_state_fingerprint
        )
        expected_seed = evidence_seed(seed_material)
        if expected_seed != item["seed"]:
            errors.append("deterministic_seed_mismatch")
        if item["seed_policy"] != SEED_POLICY:
            errors.append("unexpected_seed_policy")

        expected_seed_material_hash = hashlib.sha256(
            seed_material.encode("utf-8")
        ).hexdigest()
        if (
            manifest.get("seed_material_sha256")
            != expected_seed_material_hash
        ):
            errors.append("seed_material_sha256_mismatch")

        result_hash = _sha(item["result"])
        if result_hash != item["result_sha256"]:
            errors.append("result_sha256_mismatch")
        if int(item["result"].get("seed") or -1) != item["seed"]:
            errors.append("result_seed_mismatch")
        if item["result"].get("seed_policy") != item["seed_policy"]:
            errors.append("result_seed_policy_mismatch")
        if (
            int(
                item["result"].get("simulation_count_actual")
                or 0
            )
            != item["simulation_count"]
        ):
            errors.append("result_simulation_count_mismatch")
        if bool(item["result"].get("test_mode")) != item["test_mode"]:
            errors.append("result_test_mode_mismatch")
        if (
            item["result"].get("evidence_fingerprint_sha256")
            != expected_seed_material_hash
        ):
            errors.append("result_seed_material_hash_mismatch")

        expected_manifest_hash = _sha(manifest)
        if expected_manifest_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": expected_manifest_hash,
                "metadata": self._metadata(),
            }
        )
        if expected_fingerprint != item["run_fingerprint"]:
            errors.append("run_fingerprint_mismatch")

        try:
            dependency_verification = (
                self.dependency_resolver.verify_receipt(
                    item["dependency_receipt_id"]
                )
            )
            if not dependency_verification["ok"]:
                errors.append(
                    "dependency_receipt_verification_failed"
                )
        except (KeyError, ValueError):
            errors.append("dependency_receipt_missing")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "run_id": run_id,
            "errors": errors,
        }
