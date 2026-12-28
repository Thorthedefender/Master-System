"""CAP-205 Naughty Test S rung distribution reporter.

CAP-205 promotes the generic simulator's S0..S10 rung-achievement output into
an explicit, verifiable distribution receipt. It binds the distribution to the
verified CAP-201 run and its frozen S lattice/output-envelope inputs.

This is model-derived reporting only. It does not redefine CAP-203 threshold
geometry, claim CAP-206 directionality/cross-tab parity, or mutate evidence or
live state.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any

from services.relational.msc_naughty_test_seeded_monte_carlo import (
    NaughtyTestSeededMonteCarloEngine,
)

SCHEMA = "MSC-NAUGHTY-TEST-S-RUNG-DISTRIBUTION-1.0"
ERROR = "MSC-NAUGHTY-TEST-S-RUNG-DISTRIBUTION-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
S_LEVELS = [f"S{i}" for i in range(11)]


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


class NaughtyTestSRungDistributionEngine:
    """Materialize and verify the CAP-205 S0..S10 distribution."""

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
                CREATE TABLE IF NOT EXISTS naughty_test_s_rung_distribution_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    cap201_run_id TEXT NOT NULL,
                    dependency_receipt_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    state_fingerprint_sha256 TEXT NOT NULL,
                    simulation_count INTEGER NOT NULL,
                    test_mode INTEGER NOT NULL,
                    s_model_input_json TEXT NOT NULL,
                    s_model_input_sha256 TEXT NOT NULL,
                    s_distribution_json TEXT NOT NULL,
                    s_distribution_sha256 TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_nt_s_rung_distribution_scope
                    ON naughty_test_s_rung_distribution_receipts(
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
            "source_capability": "CAP-205",
            "audit_unit": "LT-AUDIT-MIG-205",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C08"],
            "owner": "Simulator/Distribution Reporter",
            "work_type": "SIMULATOR/UI",
            "migration_destination": "MSC Simulator Sandbox",
            "distribution_domain": "S",
            "required_levels": list(S_LEVELS),
            "required_level_count": 11,
            "s0_semantic": "no S threshold achieved in the draw",
            "cap_203_threshold_lattice_redefined_here": False,
            "cap_206_directionality_cross_tab_claimed_here": False,
            "cap_207_convergence_claimed_here": False,
            "cap_208_zero_mutation_receipt_claimed_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "s_distribution_is_source_evidence": False,
            "s_distribution_moves_formal_state": False,
            "s_distribution_mutates_source_state": False,
            "s_distribution_mutates_live_state": False,
            "s_distribution_mutates_counterpart_state": False,
            "s_distribution_mutates_relationship_state": False,
            "s_distribution_mutates_relationship_wall": False,
            "s_distribution_mutates_gates": False,
            "s_distribution_mutates_consent": False,
            "s_distribution_mutates_calibration": False,
            "s_distribution_promotes_profile": False,
            "s_distribution_executes_behavior": False,
            "rung_frequency_is_behavior_probability": False,
            "rung_frequency_is_consent_probability": False,
            "rung_frequency_is_hidden_desire_probability": False,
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
        item["s_model_input"] = self._decode(
            item.pop("s_model_input_json"),
            {},
        )
        item["s_distribution"] = self._decode(
            item.pop("s_distribution_json"),
            [],
        )
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Distribution Reporter"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["initiator_cross_tab_in_scope"] = False
        item["threshold_lattice_in_scope"] = False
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
    def _validate_s_model_input(value: Any) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, dict):
            return ["s_model_input_not_object"]
        lattice = value.get("s_lattice")
        envelope = value.get("s_output_triangular")
        if not isinstance(lattice, list) or len(lattice) != 10:
            errors.append("s_lattice_must_have_exactly_10_rows")
        else:
            levels = [
                str(row.get("level") or "")
                for row in lattice
                if isinstance(row, dict)
            ]
            if levels != [f"S{i}" for i in range(1, 11)]:
                errors.append("s_lattice_levels_not_exact_S1_S10")
            for index, row in enumerate(lattice, start=1):
                if not isinstance(row, dict):
                    errors.append(f"S{index}_prior_not_object")
                    continue
                try:
                    low = float(row["low"])
                    central = float(row["central"])
                    high = float(row["high"])
                except (KeyError, TypeError, ValueError):
                    errors.append(f"S{index}_prior_missing_numeric_bounds")
                    continue
                if not 0.0 <= low <= central <= high <= 1.0:
                    errors.append(f"S{index}_prior_bounds_invalid")
            for key in ("low", "central", "high"):
                try:
                    values = [float(row[key]) for row in lattice]
                except (KeyError, TypeError, ValueError):
                    continue
                if values != sorted(values):
                    errors.append(f"s_lattice_{key}_not_monotonic")
        if not isinstance(envelope, (list, tuple)) or len(envelope) != 3:
            errors.append("s_output_triangular_invalid")
        else:
            try:
                low, mode, high = [float(item) for item in envelope]
            except (TypeError, ValueError):
                errors.append("s_output_triangular_non_numeric")
            else:
                if not 0.0 <= low <= mode <= high <= 1.0:
                    errors.append("s_output_triangular_bounds_invalid")
        return errors

    @staticmethod
    def _validate_distribution(
        rows: Any,
        total: int,
    ) -> list[str]:
        errors: list[str] = []
        if total <= 0:
            return ["simulation_count_not_positive"]
        if not isinstance(rows, list) or len(rows) != 11:
            return ["s_distribution_must_have_exactly_11_rows"]
        levels = [
            str(row.get("level") or "")
            for row in rows
            if isinstance(row, dict)
        ]
        if levels != S_LEVELS:
            errors.append("s_distribution_levels_not_exact_S0_S10")

        exact_counts: list[int] = []
        reached_counts: list[int] = []
        for index, row in enumerate(rows):
            level = f"S{index}"
            if not isinstance(row, dict):
                errors.append(level + "_distribution_row_not_object")
                continue
            try:
                exact_raw = row["exact_highest_count"]
                reached_raw = row["reached_at_least_count"]
                exact_frequency = float(row["exact_highest_frequency"])
                reached_frequency = float(row["reached_at_least_frequency"])
            except (KeyError, TypeError, ValueError):
                errors.append(level + "_distribution_fields_invalid")
                continue
            if type(exact_raw) is not int or type(reached_raw) is not int:
                errors.append(level + "_distribution_counts_must_be_integers")
                continue
            exact = exact_raw
            reached = reached_raw
            if exact < 0 or reached < 0:
                errors.append(level + "_distribution_count_negative")
            exact_counts.append(exact)
            reached_counts.append(reached)
            if not math.isclose(
                exact_frequency,
                exact / total,
                rel_tol=0.0,
                abs_tol=1e-12,
            ):
                errors.append(level + "_exact_frequency_count_mismatch")
            if not math.isclose(
                reached_frequency,
                reached / total,
                rel_tol=0.0,
                abs_tol=1e-12,
            ):
                errors.append(level + "_reached_frequency_count_mismatch")
            if not 0.0 <= exact_frequency <= 1.0:
                errors.append(level + "_exact_frequency_out_of_range")
            if not 0.0 <= reached_frequency <= 1.0:
                errors.append(level + "_reached_frequency_out_of_range")

        if len(exact_counts) != 11 or len(reached_counts) != 11:
            return errors
        if sum(exact_counts) != total:
            errors.append("exact_highest_counts_do_not_partition_draws")
        running = 0
        expected_reached = [0] * 11
        for index in range(10, -1, -1):
            running += exact_counts[index]
            expected_reached[index] = running
        if reached_counts != expected_reached:
            errors.append("reached_at_least_counts_not_cumulative_tail")
        if reached_counts[0] != total:
            errors.append("S0_reached_at_least_must_equal_all_draws")
        if reached_counts[10] != exact_counts[10]:
            errors.append("S10_reached_at_least_must_equal_S10_exact")
        if reached_counts != sorted(reached_counts, reverse=True):
            errors.append("reached_at_least_counts_not_monotonic")
        exact_frequency_sum = sum(
            float(row.get("exact_highest_frequency") or 0.0)
            for row in rows
            if isinstance(row, dict)
        )
        if not math.isclose(
            exact_frequency_sum,
            1.0,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            errors.append("exact_highest_frequencies_do_not_sum_to_one")
        return errors

    def _extract(
        self,
        seeded: dict[str, Any],
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
        errors: list[str] = []
        dependencies = (
            seeded.get("source_manifest", {})
            .get("state_basis", {})
            .get("dependencies", {})
        )
        s_model_input = {
            "s_lattice": dependencies.get("s_lattice"),
            "s_output_triangular": dependencies.get(
                "s_output_triangular"
            ),
        }
        errors.extend(self._validate_s_model_input(s_model_input))
        result = seeded.get("result") or {}
        count = int(result.get("simulation_count_actual") or 0)
        if count != int(seeded.get("simulation_count") or 0):
            errors.append("cap201_result_simulation_count_mismatch")
        rung_achievement = result.get("rung_achievement") or {}
        distribution = rung_achievement.get("s")
        errors.extend(self._validate_distribution(distribution, count))
        return s_model_input, list(distribution or []), errors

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
            raise ValueError(ERROR + ": CAP-201 run belongs to another relation")
        verification = self.seeded_monte_carlo.verify_run(cap201_run_id)
        if not verification["ok"]:
            raise ValueError(
                ERROR + ": CAP-201 run failed verification: "
                + ",".join(verification["errors"])
            )

        s_model_input, distribution, errors = self._extract(seeded)
        if errors:
            raise ValueError(
                ERROR + ": S rung distribution contract failed: "
                + ",".join(errors)
            )
        model_hash = _sha(s_model_input)
        distribution_hash = _sha(distribution)

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM naughty_test_s_rung_distribution_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            expected = {
                "cap201_run_id": cap201_run_id,
                "s_model_input_sha256": model_hash,
                "s_distribution_sha256": distribution_hash,
                "note": note,
            }
            actual = {key: existing[key] for key in expected}
            if actual != expected:
                raise ValueError(
                    ERROR
                    + ": request_id already has a different S distribution receipt"
                )
            check = self.verify_receipt(existing["receipt_id"])
            if not check["ok"]:
                raise RuntimeError(
                    ERROR + ": existing S distribution receipt failed verification"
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
            "state_fingerprint_sha256": seeded["state_fingerprint_sha256"],
            "simulation_count": int(result["simulation_count_actual"]),
            "test_mode": bool(result["test_mode"]),
            "s_model_input_sha256": model_hash,
            "s_distribution_sha256": distribution_hash,
            "required_levels": list(S_LEVELS),
            "execution_contract": {
                "verified_cap201_run_required": True,
                "frozen_s_lattice_and_output_envelope_bound": True,
                "exact_S0_through_S10_axis_required": True,
                "exact_counts_partition_all_draws": True,
                "exact_frequencies_sum_to_one": True,
                "reached_at_least_is_cumulative_tail": True,
                "S0_reached_at_least_equals_all_draws": True,
                "threshold_lattice_redefined": False,
                "initiator_cross_tab_claimed": False,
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
        receipt_id = "nt-sdist-" + uuid.uuid4().hex

        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO naughty_test_s_rung_distribution_receipts(
                    receipt_id,relation_id,request_id,cap201_run_id,
                    dependency_receipt_id,profile_id,state_fingerprint_sha256,
                    simulation_count,test_mode,s_model_input_json,
                    s_model_input_sha256,s_distribution_json,
                    s_distribution_sha256,source_manifest_json,
                    source_manifest_sha256,receipt_fingerprint,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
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
                    _json(s_model_input),
                    model_hash,
                    _json(distribution),
                    distribution_hash,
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
                "NAUGHTY_TEST_S_RUNG_DISTRIBUTION_CAP205",
                "naughty_test_s_rung_distribution_receipt",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "cap201_run_id": cap201_run_id,
                    "simulation_count": int(result["simulation_count_actual"]),
                    "test_mode": bool(result["test_mode"]),
                    "levels": list(S_LEVELS),
                    "threshold_lattice_redefined": False,
                    "initiator_cross_tab_claimed": False,
                    "simulation_output_is_evidence": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM naughty_test_s_rung_distribution_receipts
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
            SELECT * FROM naughty_test_s_rung_distribution_receipts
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
                SELECT * FROM naughty_test_s_rung_distribution_receipts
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
            "cap201_run_id_mismatch": (item["cap201_run_id"], manifest.get("cap201_run_id")),
            "dependency_receipt_id_mismatch": (
                item["dependency_receipt_id"],
                manifest.get("dependency_receipt_id"),
            ),
            "profile_id_mismatch": (item["profile_id"], manifest.get("profile_id")),
            "state_fingerprint_mismatch": (
                item["state_fingerprint_sha256"],
                manifest.get("state_fingerprint_sha256"),
            ),
            "simulation_count_mismatch": (
                item["simulation_count"],
                manifest.get("simulation_count"),
            ),
            "test_mode_mismatch": (item["test_mode"], manifest.get("test_mode")),
            "s_model_input_sha256_manifest_mismatch": (
                item["s_model_input_sha256"],
                manifest.get("s_model_input_sha256"),
            ),
            "s_distribution_sha256_manifest_mismatch": (
                item["s_distribution_sha256"],
                manifest.get("s_distribution_sha256"),
            ),
            "note_mismatch": (item["note"], manifest.get("note")),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)

        errors.extend(self._validate_s_model_input(item["s_model_input"]))
        errors.extend(
            self._validate_distribution(
                item["s_distribution"],
                int(item["simulation_count"]),
            )
        )
        if _sha(item["s_model_input"]) != item["s_model_input_sha256"]:
            errors.append("s_model_input_sha256_mismatch")
        if _sha(item["s_distribution"]) != item["s_distribution_sha256"]:
            errors.append("s_distribution_sha256_mismatch")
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
            seeded = self._load_cap201_run(item["cap201_run_id"])
            cap201_verification = self.seeded_monte_carlo.verify_run(
                item["cap201_run_id"]
            )
            if not cap201_verification["ok"]:
                errors.append("cap201_verification_failed")
            model_input, distribution, extract_errors = self._extract(seeded)
            errors.extend(extract_errors)
            if _sha(model_input) != item["s_model_input_sha256"]:
                errors.append("cap201_s_model_input_mismatch")
            if _sha(distribution) != item["s_distribution_sha256"]:
                errors.append("cap201_s_distribution_mismatch")
            if seeded["run_fingerprint"] != manifest.get("cap201_run_fingerprint"):
                errors.append("cap201_run_fingerprint_mismatch")
        except (KeyError, TypeError, ValueError):
            errors.append("cap201_run_missing_or_invalid")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "receipt_id": receipt_id,
            "errors": errors,
        }
