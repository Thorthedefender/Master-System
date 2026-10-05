"""CAP-208 Naughty Test simulator zero-mutation receipt.

The recovered C08 simulator contract already states that Monte Carlo execution
must not mutate evidence, gate state, the formal relationship wall, or the
historical/current frontiers. CAP-208 makes that safety boundary durable.

The receipt is derived only from a verified CAP-201 run. It verifies the exact
generic simulator mutation assertions, binds the returned gate/frontier echoes
back to the frozen CAP-200 state basis, and relies on CAP-201 readback
verification (which includes CAP-200 profile/dependency integrity).

The proof scope is the simulator-visible frozen authority state. It does not
claim that unrelated external writers cannot add new state after the frozen
simulation horizon.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from services.relational.msc_naughty_test_seeded_monte_carlo import (
    NaughtyTestSeededMonteCarloEngine,
)


SCHEMA = "MSC-NAUGHTY-TEST-ZERO-MUTATION-RECEIPT-1.0"
ERROR = "MSC-NAUGHTY-TEST-ZERO-MUTATION-RECEIPT-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
STATUS = "VERIFIED_ZERO_MUTATION"
MUTATION_ASSERTION_KEYS = (
    "source_evidence_mutated",
    "gate_state_mutated",
    "formal_wall_mutated",
    "historical_frontier_mutated",
    "current_frontier_mutated",
)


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


class NaughtyTestZeroMutationReceiptEngine:
    """Materialize and verify CAP-208 simulator zero-mutation receipts."""

    def __init__(
        self,
        store: Any,
        *,
        seeded_monte_carlo: NaughtyTestSeededMonteCarloEngine | None = None,
    ) -> None:
        self.store = store
        self.seeded_monte_carlo = (
            seeded_monte_carlo
            if seeded_monte_carlo is not None
            else NaughtyTestSeededMonteCarloEngine(store)
        )
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS naughty_test_zero_mutation_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    cap201_run_id TEXT NOT NULL,
                    dependency_receipt_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    state_fingerprint_sha256 TEXT NOT NULL,
                    simulation_count INTEGER NOT NULL,
                    test_mode INTEGER NOT NULL,
                    mutation_assertions_json TEXT NOT NULL,
                    mutation_assertions_sha256 TEXT NOT NULL,
                    frozen_authority_snapshot_json TEXT NOT NULL,
                    frozen_authority_snapshot_sha256 TEXT NOT NULL,
                    output_authority_echo_json TEXT NOT NULL,
                    output_authority_echo_sha256 TEXT NOT NULL,
                    zero_mutation_status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_nt_zero_mutation_scope
                    ON naughty_test_zero_mutation_receipts(
                        relation_id,created_at DESC,cap201_run_id
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-208",
            "audit_unit": "LT-AUDIT-MIG-208",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C08"],
            "owner": "Simulator/Sandbox Guard",
            "work_type": "SIMULATOR/SAFETY",
            "migration_destination": "MSC Simulator Sandbox",
            "required_mutation_assertions": list(MUTATION_ASSERTION_KEYS),
            "required_mutation_assertion_value": False,
            "frozen_gate_state_echo_required": True,
            "frozen_historical_frontier_echo_required": True,
            "frozen_current_frontier_echo_required": True,
            "cap201_and_cap200_readback_verification_required": True,
            "unrelated_external_writes_after_frozen_horizon_claimed": False,
            "cap_209_hydraulic_pressure_claimed_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "receipt_is_source_evidence": False,
            "receipt_moves_formal_state": False,
            "receipt_mutates_source_state": False,
            "receipt_mutates_live_state": False,
            "receipt_mutates_counterpart_state": False,
            "receipt_mutates_relationship_state": False,
            "receipt_mutates_relationship_wall": False,
            "receipt_mutates_gates": False,
            "receipt_mutates_consent": False,
            "receipt_mutates_calibration": False,
            "receipt_promotes_profile": False,
            "receipt_executes_behavior": False,
            "simulation_output_can_override_gate_evidence": False,
            "simulation_output_can_advance_frontiers": False,
        }

    @staticmethod
    def _decode(raw: str | None, default: Any) -> Any:
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["test_mode"] = bool(item["test_mode"])
        item["mutation_assertions"] = self._decode(
            item.pop("mutation_assertions_json"), {}
        )
        item["frozen_authority_snapshot"] = self._decode(
            item.pop("frozen_authority_snapshot_json"), {}
        )
        item["output_authority_echo"] = self._decode(
            item.pop("output_authority_echo_json"), {}
        )
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"), {}
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Sandbox Guard"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["zero_mutation_verified"] = (
            item["zero_mutation_status"] == STATUS
        )
        item["proof_scope"] = (
            "SIMULATOR_VISIBLE_FROZEN_AUTHORITY_STATE"
        )
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["profile_promoted"] = False
        item["automatic_behavior_executed"] = False
        return item

    def _load_cap201_run(self, run_id: str) -> dict[str, Any]:
        run_id = self._clean(run_id, 300)
        if not run_id:
            raise ValueError(ERROR + ": cap201_run_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT relation_id,dependency_receipt_id
                FROM naughty_test_seeded_monte_carlo_runs
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
        if row is None:
            raise KeyError(run_id)
        items = self.seeded_monte_carlo.list_runs(
            row["relation_id"],
            dependency_receipt_id=row["dependency_receipt_id"],
            limit=500,
        )
        for item in items:
            if item["run_id"] == run_id:
                return item
        raise KeyError(run_id)

    @staticmethod
    def _extract(
        seeded: dict[str, Any],
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        list[str],
    ]:
        errors: list[str] = []
        manifest = seeded.get("source_manifest") or {}
        state_basis = manifest.get("state_basis") or {}
        dependencies = state_basis.get("dependencies") or {}
        result = seeded.get("result") or {}
        assertions = result.get("assertions") or {}

        mutation_assertions = {
            key: assertions.get(key)
            for key in MUTATION_ASSERTION_KEYS
        }
        for key in MUTATION_ASSERTION_KEYS:
            if key not in assertions:
                errors.append(key + "_assertion_missing")
            elif assertions.get(key) is not False:
                errors.append(key + "_must_be_false")

        frozen_authority_snapshot = {
            "profile_id": state_basis.get("profile_id"),
            "profile_version": state_basis.get("profile_version"),
            "semantic_schema": state_basis.get("semantic_schema"),
            "evidence_horizon_sequence": state_basis.get(
                "evidence_horizon_sequence"
            ),
            "evidence_fingerprint": state_basis.get(
                "evidence_fingerprint"
            ),
            "gate_state": dependencies.get("gate_snapshot"),
            "historical_frontiers": dependencies.get(
                "historical_frontiers"
            ),
            "current_frontiers": dependencies.get(
                "current_frontiers"
            ),
            "state_fingerprint_sha256": seeded.get(
                "state_fingerprint_sha256"
            ),
        }
        rung = result.get("rung_achievement") or {}
        output_authority_echo = {
            "seed_material_sha256": result.get(
                "evidence_fingerprint_sha256"
            ),
            "gate_state": result.get("gate_state"),
            "historical_frontiers": rung.get(
                "historical_frontiers"
            ),
            "current_frontiers": rung.get("current_frontiers"),
        }

        if not frozen_authority_snapshot["profile_id"]:
            errors.append("frozen_profile_id_missing")
        if not frozen_authority_snapshot["profile_version"]:
            errors.append("frozen_profile_version_missing")
        if not frozen_authority_snapshot["semantic_schema"]:
            errors.append("frozen_semantic_schema_missing")
        if frozen_authority_snapshot["evidence_fingerprint"] is None:
            errors.append("frozen_evidence_fingerprint_missing")
        if frozen_authority_snapshot["gate_state"] is None:
            errors.append("frozen_gate_state_missing")
        if frozen_authority_snapshot["historical_frontiers"] is None:
            errors.append("frozen_historical_frontiers_missing")
        if frozen_authority_snapshot["current_frontiers"] is None:
            errors.append("frozen_current_frontiers_missing")

        if (
            output_authority_echo["gate_state"]
            != frozen_authority_snapshot["gate_state"]
        ):
            errors.append("gate_state_echo_mismatch")
        if (
            output_authority_echo["historical_frontiers"]
            != frozen_authority_snapshot["historical_frontiers"]
        ):
            errors.append("historical_frontier_echo_mismatch")
        if (
            output_authority_echo["current_frontiers"]
            != frozen_authority_snapshot["current_frontiers"]
        ):
            errors.append("current_frontier_echo_mismatch")
        expected_seed_material_hash = manifest.get(
            "seed_material_sha256"
        )
        if (
            output_authority_echo["seed_material_sha256"]
            != expected_seed_material_hash
        ):
            errors.append("seed_material_echo_mismatch")
        if (
            frozen_authority_snapshot["state_fingerprint_sha256"]
            != manifest.get("state_fingerprint_sha256")
        ):
            errors.append("state_fingerprint_binding_mismatch")
        if assertions.get("gate_evidence_overrides_model") is not True:
            errors.append("gate_evidence_override_assertion_missing")
        if assertions.get("consent_frontier_independent") is not True:
            errors.append("consent_frontier_independent_assertion_missing")
        if assertions.get("action_frontier_equals_consent_frontier") is not False:
            errors.append("action_consent_frontier_separation_assertion_invalid")

        return (
            mutation_assertions,
            frozen_authority_snapshot,
            output_authority_echo,
            errors,
        )

    def run(
        self,
        *,
        relation_id: str,
        request_id: str,
        cap201_run_id: str,
        note: str = "",
        actor: str = "simulator",
    ) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        request_id = self._clean(request_id, 300)
        cap201_run_id = self._clean(cap201_run_id, 300)
        note = self._clean(note, 8000)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if not request_id:
            raise ValueError(ERROR + ": request_id is required")
        if not cap201_run_id:
            raise ValueError(ERROR + ": cap201_run_id is required")
        self.store.get_relation(relation_id)

        seeded = self._load_cap201_run(cap201_run_id)
        if seeded["relation_id"] != relation_id:
            raise ValueError(
                ERROR + ": CAP-201 run belongs to another relation"
            )
        verification = self.seeded_monte_carlo.verify_run(
            cap201_run_id
        )
        if not verification["ok"]:
            raise ValueError(
                ERROR + ": CAP-201 run failed verification: "
                + ",".join(verification["errors"])
            )

        (
            mutation_assertions,
            frozen_snapshot,
            output_echo,
            errors,
        ) = self._extract(seeded)
        if errors:
            raise ValueError(
                ERROR + ": zero-mutation contract failed: "
                + ",".join(errors)
            )

        assertions_hash = _sha(mutation_assertions)
        frozen_hash = _sha(frozen_snapshot)
        output_hash = _sha(output_echo)

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM naughty_test_zero_mutation_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            expected = {
                "cap201_run_id": cap201_run_id,
                "mutation_assertions_sha256": assertions_hash,
                "frozen_authority_snapshot_sha256": frozen_hash,
                "output_authority_echo_sha256": output_hash,
                "zero_mutation_status": STATUS,
                "note": note,
            }
            actual = {key: existing[key] for key in expected}
            if actual != expected:
                raise ValueError(
                    ERROR
                    + ": request_id already has a different "
                    + "zero-mutation receipt"
                )
            check = self.verify_receipt(existing["receipt_id"])
            if not check["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing zero-mutation receipt failed "
                    + "verification"
                )
            existing["verification"] = check
            existing["deduplicated"] = True
            return existing

        result = seeded["result"]
        source_manifest = {
            "relation_id": relation_id,
            "request_id": request_id,
            "cap201_run_id": cap201_run_id,
            "cap201_run_fingerprint": seeded["run_fingerprint"],
            "dependency_receipt_id": seeded["dependency_receipt_id"],
            "profile_id": seeded["profile_id"],
            "state_fingerprint_sha256": seeded[
                "state_fingerprint_sha256"
            ],
            "simulation_count": int(
                result["simulation_count_actual"]
            ),
            "test_mode": bool(result["test_mode"]),
            "mutation_assertions_sha256": assertions_hash,
            "frozen_authority_snapshot_sha256": frozen_hash,
            "output_authority_echo_sha256": output_hash,
            "zero_mutation_status": STATUS,
            "proof_scope": (
                "SIMULATOR_VISIBLE_FROZEN_AUTHORITY_STATE"
            ),
            "execution_contract": {
                "verified_cap201_run_required": True,
                "verified_cap200_dependency_required_via_cap201": True,
                "source_evidence_mutated_false_required": True,
                "gate_state_mutated_false_required": True,
                "formal_wall_mutated_false_required": True,
                "historical_frontier_mutated_false_required": True,
                "current_frontier_mutated_false_required": True,
                "gate_state_echo_matches_frozen_state": True,
                "historical_frontier_echo_matches_frozen_state": True,
                "current_frontier_echo_matches_frozen_state": True,
                "seed_material_hash_echo_matches_cap201": True,
                "gate_evidence_overrides_model": True,
                "consent_frontier_independent": True,
                "action_and_consent_frontiers_separated": True,
                "unrelated_external_writes_after_horizon_claimed": False,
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
        receipt_id = "nt-zero-mutation-" + uuid.uuid4().hex

        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO naughty_test_zero_mutation_receipts(
                    receipt_id,relation_id,request_id,cap201_run_id,
                    dependency_receipt_id,profile_id,
                    state_fingerprint_sha256,simulation_count,test_mode,
                    mutation_assertions_json,
                    mutation_assertions_sha256,
                    frozen_authority_snapshot_json,
                    frozen_authority_snapshot_sha256,
                    output_authority_echo_json,
                    output_authority_echo_sha256,
                    zero_mutation_status,source_manifest_json,
                    source_manifest_sha256,receipt_fingerprint,
                    note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    receipt_id,
                    relation_id,
                    request_id,
                    cap201_run_id,
                    seeded["dependency_receipt_id"],
                    seeded["profile_id"],
                    seeded["state_fingerprint_sha256"],
                    int(result["simulation_count_actual"]),
                    int(bool(result["test_mode"])),
                    _json(mutation_assertions),
                    assertions_hash,
                    _json(frozen_snapshot),
                    frozen_hash,
                    _json(output_echo),
                    output_hash,
                    STATUS,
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
                "NAUGHTY_TEST_ZERO_MUTATION_RECEIPT_CAP208",
                "naughty_test_zero_mutation_receipt",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "cap201_run_id": cap201_run_id,
                    "simulation_count": int(
                        result["simulation_count_actual"]
                    ),
                    "test_mode": bool(result["test_mode"]),
                    "zero_mutation_status": STATUS,
                    "proof_scope": (
                        "SIMULATOR_VISIBLE_FROZEN_AUTHORITY_STATE"
                    ),
                    "simulation_output_is_evidence": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM naughty_test_zero_mutation_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        item = self._item(row)
        item["deduplicated"] = False
        item["verification"] = self.verify_receipt(receipt_id)
        return item

    def list_receipts(
        self,
        relation_id: str,
        *,
        cap201_run_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        run_id = self._clean(cap201_run_id, 300) or None
        limit = max(1, min(500, int(limit)))
        sql = """
            SELECT * FROM naughty_test_zero_mutation_receipts
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if run_id is not None:
            sql += " AND cap201_run_id=?"
            params.append(run_id)
        sql += " ORDER BY created_at DESC,receipt_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def latest_receipt(
        self,
        relation_id: str,
        *,
        cap201_run_id: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_receipts(
            relation_id,
            cap201_run_id=cap201_run_id,
            limit=1,
        )
        return items[0] if items else None

    def verify_receipt(self, receipt_id: str) -> dict[str, Any]:
        receipt_id = self._clean(receipt_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM naughty_test_zero_mutation_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        if row is None:
            raise KeyError(receipt_id)
        item = self._item(row)
        manifest = item["source_manifest"]
        errors: list[str] = []

        checks = {
            "relation_id_mismatch": (
                item["relation_id"],
                manifest.get("relation_id"),
            ),
            "request_id_mismatch": (
                item["request_id"],
                manifest.get("request_id"),
            ),
            "cap201_run_id_mismatch": (
                item["cap201_run_id"],
                manifest.get("cap201_run_id"),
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
            "simulation_count_mismatch": (
                item["simulation_count"],
                manifest.get("simulation_count"),
            ),
            "test_mode_mismatch": (
                item["test_mode"],
                manifest.get("test_mode"),
            ),
            "mutation_assertions_sha256_manifest_mismatch": (
                item["mutation_assertions_sha256"],
                manifest.get("mutation_assertions_sha256"),
            ),
            "frozen_authority_snapshot_sha256_manifest_mismatch": (
                item["frozen_authority_snapshot_sha256"],
                manifest.get(
                    "frozen_authority_snapshot_sha256"
                ),
            ),
            "output_authority_echo_sha256_manifest_mismatch": (
                item["output_authority_echo_sha256"],
                manifest.get("output_authority_echo_sha256"),
            ),
            "zero_mutation_status_mismatch": (
                item["zero_mutation_status"],
                manifest.get("zero_mutation_status"),
            ),
            "note_mismatch": (
                item["note"],
                manifest.get("note"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)

        if item["zero_mutation_status"] != STATUS:
            errors.append("zero_mutation_status_invalid")
        if _sha(item["mutation_assertions"]) != item[
            "mutation_assertions_sha256"
        ]:
            errors.append("mutation_assertions_sha256_mismatch")
        if _sha(item["frozen_authority_snapshot"]) != item[
            "frozen_authority_snapshot_sha256"
        ]:
            errors.append(
                "frozen_authority_snapshot_sha256_mismatch"
            )
        if _sha(item["output_authority_echo"]) != item[
            "output_authority_echo_sha256"
        ]:
            errors.append("output_authority_echo_sha256_mismatch")
        if _sha(manifest) != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        if (
            manifest.get("proof_scope")
            != "SIMULATOR_VISIBLE_FROZEN_AUTHORITY_STATE"
        ):
            errors.append("proof_scope_mismatch")
        execution = manifest.get("execution_contract") or {}
        if execution.get(
            "unrelated_external_writes_after_horizon_claimed"
        ) is not False:
            errors.append("external_write_scope_overclaimed")
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": _sha(manifest),
                "metadata": self._metadata(),
            }
        )
        if expected_fingerprint != item["receipt_fingerprint"]:
            errors.append("receipt_fingerprint_mismatch")

        for key in MUTATION_ASSERTION_KEYS:
            if item["mutation_assertions"].get(key) is not False:
                errors.append(key + "_persisted_assertion_invalid")

        try:
            seeded = self._load_cap201_run(item["cap201_run_id"])
            cap201_verification = self.seeded_monte_carlo.verify_run(
                item["cap201_run_id"]
            )
            if not cap201_verification["ok"]:
                errors.append("cap201_verification_failed")
            (
                mutation_assertions,
                frozen_snapshot,
                output_echo,
                extract_errors,
            ) = self._extract(seeded)
            errors.extend(extract_errors)
            if _sha(mutation_assertions) != item[
                "mutation_assertions_sha256"
            ]:
                errors.append("cap201_mutation_assertions_mismatch")
            if _sha(frozen_snapshot) != item[
                "frozen_authority_snapshot_sha256"
            ]:
                errors.append(
                    "cap201_frozen_authority_snapshot_mismatch"
                )
            if _sha(output_echo) != item[
                "output_authority_echo_sha256"
            ]:
                errors.append("cap201_output_authority_echo_mismatch")
            if seeded["run_fingerprint"] != manifest.get(
                "cap201_run_fingerprint"
            ):
                errors.append("cap201_run_fingerprint_mismatch")
        except (KeyError, TypeError, ValueError):
            errors.append("cap201_run_missing_or_invalid")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "receipt_id": receipt_id,
            "errors": errors,
        }
