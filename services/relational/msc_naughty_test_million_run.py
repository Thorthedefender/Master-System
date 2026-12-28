"""CAP-202 Naughty Test one-million-run execution mode.

CAP-202 formalizes the production draw-count contract that was previously only
enforced inside the generic relational simulator. It executes CAP-201 with the
canonical one-million draw count, forbids test mode, verifies the seeded run,
and persists an immutable release-mode receipt.

This capability does not independently claim CAP-203..CAP-208 lattice,
distribution, directionality, convergence, or zero-mutation parity.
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
from services.relational.msc_relational_simulator import SIMULATION_COUNT_REQUIRED


SCHEMA = "MSC-NAUGHTY-TEST-MILLION-RUN-1.0"
ERROR = "MSC-NAUGHTY-TEST-MILLION-RUN-001"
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


class NaughtyTestMillionRunEngine:
    """Execute and receipt the canonical CAP-202 production run mode."""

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
                CREATE TABLE IF NOT EXISTS naughty_test_million_run_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    dependency_receipt_id TEXT NOT NULL,
                    cap201_run_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    state_fingerprint_sha256 TEXT NOT NULL,
                    simulation_count INTEGER NOT NULL,
                    result_sha256 TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_nt_million_run_scope
                    ON naughty_test_million_run_receipts(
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
            "source_capability": "CAP-202",
            "audit_unit": "LT-AUDIT-MIG-202",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C08 Sept17"],
            "owner": "Simulator/Monte Carlo Core",
            "work_type": "SIMULATOR",
            "migration_destination": "MSC Simulator Sandbox",
            "execution_mode": "PRODUCTION_EXACTLY_ONE_MILLION_DRAWS",
            "required_draw_count": SIMULATION_COUNT_REQUIRED,
            "test_mode_allowed": False,
            "cap_201_seeded_execution_required": True,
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
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "million_run_output_is_source_evidence": False,
            "million_run_output_moves_formal_state": False,
            "million_run_output_mutates_source_state": False,
            "million_run_output_mutates_live_state": False,
            "million_run_output_mutates_counterpart_state": False,
            "million_run_output_mutates_relationship_state": False,
            "million_run_output_mutates_relationship_wall": False,
            "million_run_output_mutates_gates": False,
            "million_run_output_mutates_consent": False,
            "million_run_output_mutates_calibration": False,
            "million_run_output_promotes_profile": False,
            "million_run_output_executes_behavior": False,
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

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Monte Carlo Core"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["production_mode"] = True
        item["test_mode"] = False
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["profile_promoted"] = False
        item["automatic_behavior_executed"] = False
        return item

    def _load_cap201_run(self, run_id: str) -> dict[str, Any]:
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
    def _validate_seeded_run(item: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        if int(item.get("simulation_count") or 0) != SIMULATION_COUNT_REQUIRED:
            errors.append("cap201_run_not_one_million_draws")
        if bool(item.get("test_mode")):
            errors.append("cap201_run_is_test_mode")
        result = item.get("result") or {}
        if int(result.get("simulation_count_required") or 0) != SIMULATION_COUNT_REQUIRED:
            errors.append("result_required_count_mismatch")
        if int(result.get("simulation_count_actual") or 0) != SIMULATION_COUNT_REQUIRED:
            errors.append("result_actual_count_mismatch")
        if bool(result.get("test_mode")):
            errors.append("result_is_test_mode")
        if not bool(result.get("release_valid")):
            errors.append("result_not_release_valid")
        return errors

    def run(
        self,
        *,
        relation_id: str,
        request_id: str,
        dependency_receipt_id: str,
        cap201_request_id: str | None = None,
        note: str = "",
        actor: str = "simulator",
    ) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        request_id = self._clean(request_id, 300)
        dependency_receipt_id = self._clean(dependency_receipt_id, 300)
        cap201_request_id = self._clean(
            cap201_request_id or ("cap202-mc-" + request_id),
            300,
        )
        note = self._clean(note, 8000)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if not request_id:
            raise ValueError(ERROR + ": request_id is required")
        if not dependency_receipt_id:
            raise ValueError(ERROR + ": dependency_receipt_id is required")
        self.store.get_relation(relation_id)

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM naughty_test_million_run_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            manifest = existing["source_manifest"]
            expected = {
                "dependency_receipt_id": dependency_receipt_id,
                "cap201_request_id": cap201_request_id,
                "note": note,
            }
            actual = {
                "dependency_receipt_id": existing["dependency_receipt_id"],
                "cap201_request_id": manifest.get("cap201_request_id"),
                "note": existing["note"],
            }
            if actual != expected:
                raise ValueError(
                    ERROR + ": request_id already has a different million-run receipt"
                )
            verification = self.verify_receipt(existing["receipt_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing million-run receipt failed verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            existing["seeded_monte_carlo"] = self._load_cap201_run(
                existing["cap201_run_id"]
            )
            return existing

        seeded = self.seeded_monte_carlo.run(
            relation_id=relation_id,
            request_id=cap201_request_id,
            dependency_receipt_id=dependency_receipt_id,
            simulation_count=SIMULATION_COUNT_REQUIRED,
            test_mode=False,
            note="CAP-202 canonical one-million production execution",
            actor=actor,
        )
        cap201_verification = self.seeded_monte_carlo.verify_run(seeded["run_id"])
        errors = [] if cap201_verification["ok"] else [
            "cap201_verification_failed"
        ]
        errors.extend(self._validate_seeded_run(seeded))
        if errors:
            raise RuntimeError(
                ERROR + ": production run failed CAP-202 contract: " + ",".join(errors)
            )

        result = seeded["result"]
        source_manifest = {
            "relation_id": relation_id,
            "request_id": request_id,
            "dependency_receipt_id": dependency_receipt_id,
            "cap201_request_id": cap201_request_id,
            "cap201_run_id": seeded["run_id"],
            "cap201_run_fingerprint": seeded["run_fingerprint"],
            "profile_id": seeded["profile_id"],
            "state_fingerprint_sha256": seeded["state_fingerprint_sha256"],
            "simulation_count_required": SIMULATION_COUNT_REQUIRED,
            "simulation_count_actual": int(result["simulation_count_actual"]),
            "test_mode": False,
            "release_valid": True,
            "result_sha256": seeded["result_sha256"],
            "execution_contract": {
                "exactly_one_million_draws": True,
                "test_mode_forbidden": True,
                "cap201_verified_before_receipt": True,
                "frozen_cap200_dependency_receipt_used": True,
                "simulation_output_is_source_evidence": False,
                "cap203_through_cap208_claimed": False,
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
        receipt_id = "nt-1m-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO naughty_test_million_run_receipts(
                    receipt_id,relation_id,request_id,dependency_receipt_id,
                    cap201_run_id,profile_id,state_fingerprint_sha256,
                    simulation_count,result_sha256,source_manifest_json,
                    source_manifest_sha256,receipt_fingerprint,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    receipt_id,
                    relation_id,
                    request_id,
                    dependency_receipt_id,
                    seeded["run_id"],
                    seeded["profile_id"],
                    seeded["state_fingerprint_sha256"],
                    SIMULATION_COUNT_REQUIRED,
                    seeded["result_sha256"],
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
                "NAUGHTY_TEST_MILLION_RUN_CAP202",
                "naughty_test_million_run_receipt",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "dependency_receipt_id": dependency_receipt_id,
                    "cap201_run_id": seeded["run_id"],
                    "simulation_count": SIMULATION_COUNT_REQUIRED,
                    "test_mode": False,
                    "release_valid": True,
                    "simulation_output_is_evidence": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM naughty_test_million_run_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        item = self._item(row)
        item["seeded_monte_carlo"] = seeded
        item["deduplicated"] = False
        item["verification"] = self.verify_receipt(receipt_id)
        return item

    def list_receipts(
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
        dep_id = self._clean(dependency_receipt_id, 300) or None
        limit = max(1, min(500, int(limit)))
        sql = """
            SELECT * FROM naughty_test_million_run_receipts
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if dep_id is not None:
            sql += " AND dependency_receipt_id=?"
            params.append(dep_id)
        sql += " ORDER BY created_at DESC,receipt_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def latest_receipt(
        self,
        relation_id: str,
        *,
        dependency_receipt_id: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_receipts(
            relation_id,
            dependency_receipt_id=dependency_receipt_id,
            limit=1,
        )
        return items[0] if items else None

    def verify_receipt(self, receipt_id: str) -> dict[str, Any]:
        receipt_id = self._clean(receipt_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM naughty_test_million_run_receipts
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
            "relation_id_mismatch": (item["relation_id"], manifest.get("relation_id")),
            "request_id_mismatch": (item["request_id"], manifest.get("request_id")),
            "dependency_receipt_id_mismatch": (
                item["dependency_receipt_id"],
                manifest.get("dependency_receipt_id"),
            ),
            "cap201_run_id_mismatch": (
                item["cap201_run_id"],
                manifest.get("cap201_run_id"),
            ),
            "profile_id_mismatch": (item["profile_id"], manifest.get("profile_id")),
            "state_fingerprint_mismatch": (
                item["state_fingerprint_sha256"],
                manifest.get("state_fingerprint_sha256"),
            ),
            "simulation_count_mismatch": (
                item["simulation_count"],
                manifest.get("simulation_count_actual"),
            ),
            "result_sha256_mismatch": (
                item["result_sha256"],
                manifest.get("result_sha256"),
            ),
            "note_mismatch": (item["note"], manifest.get("note")),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)
        if int(item["simulation_count"]) != SIMULATION_COUNT_REQUIRED:
            errors.append("receipt_not_one_million_draws")
        if int(manifest.get("simulation_count_required") or 0) != SIMULATION_COUNT_REQUIRED:
            errors.append("manifest_required_count_mismatch")
        if bool(manifest.get("test_mode")):
            errors.append("manifest_test_mode_true")
        if not bool(manifest.get("release_valid")):
            errors.append("manifest_release_valid_false")

        if _sha(manifest) != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": _sha(manifest),
                "metadata": self._metadata(),
            }
        )
        if expected_fingerprint != item["receipt_fingerprint"]:
            errors.append("receipt_fingerprint_mismatch")

        try:
            cap201_verification = self.seeded_monte_carlo.verify_run(
                item["cap201_run_id"]
            )
            if not cap201_verification["ok"]:
                errors.append("cap201_verification_failed")
            seeded = self._load_cap201_run(item["cap201_run_id"])
            errors.extend(self._validate_seeded_run(seeded))
            if seeded["run_fingerprint"] != manifest.get("cap201_run_fingerprint"):
                errors.append("cap201_run_fingerprint_mismatch")
            if seeded["result_sha256"] != item["result_sha256"]:
                errors.append("cap201_result_sha256_mismatch")
        except (KeyError, ValueError):
            errors.append("cap201_run_missing")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "receipt_id": receipt_id,
            "errors": errors,
        }
