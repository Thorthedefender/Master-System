"""CAP-207 Naughty Test simulator convergence diagnostics.

CAP-207 promotes the generic V2.2 simulator's checkpoint-vs-full-run
convergence diagnostic into a first-class durable receipt over a verified
CAP-201 run.

The recovered source does not define a numeric acceptance tolerance for the
maximum threshold-quantile delta. CAP-207 therefore verifies the diagnostic
mathematically and preserves the measured delta without inventing a pass/fail
threshold.

This is model-derived diagnostic output only. It does not mutate evidence,
relationship state, gates, consent, calibration, or simulator inputs, and it
does not claim the CAP-208 zero-mutation receipt.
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


SCHEMA = "MSC-NAUGHTY-TEST-CONVERGENCE-CHECK-1.0"
ERROR = "MSC-NAUGHTY-TEST-CONVERGENCE-CHECK-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
METHOD = "shared-rank histogram checkpoint vs full-run threshold quantiles"
HISTOGRAM_BINS = 2000
QUANTILES = (0.05, 0.5, 0.95)
S_LEVELS = [f"S{i}" for i in range(1, 11)]
R_LEVELS = [f"R{i}" for i in range(1, 11)]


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


def _close(left: Any, right: Any) -> bool:
    try:
        return math.isclose(
            float(left),
            float(right),
            rel_tol=0.0,
            abs_tol=1e-12,
        )
    except (TypeError, ValueError):
        return False


class NaughtyTestConvergenceCheckEngine:
    """Materialize and verify CAP-207 convergence diagnostics."""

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
                CREATE TABLE IF NOT EXISTS naughty_test_convergence_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    cap201_run_id TEXT NOT NULL,
                    dependency_receipt_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    state_fingerprint_sha256 TEXT NOT NULL,
                    simulation_count INTEGER NOT NULL,
                    test_mode INTEGER NOT NULL,
                    convergence_input_json TEXT NOT NULL,
                    convergence_input_sha256 TEXT NOT NULL,
                    convergence_diagnostic_json TEXT NOT NULL,
                    convergence_diagnostic_sha256 TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_nt_convergence_scope
                    ON naughty_test_convergence_receipts(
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
            "source_capability": "CAP-207",
            "audit_unit": "LT-AUDIT-MIG-207",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C08"],
            "owner": "Simulator/Diagnostics",
            "work_type": "SIMULATOR/ACCEPTANCE",
            "migration_destination": "MSC Simulator Sandbox",
            "method": METHOD,
            "histogram_bins": HISTOGRAM_BINS,
            "quantiles": list(QUANTILES),
            "required_detail_rows": 60,
            "numeric_acceptance_threshold_defined_by_source": False,
            "threshold_policy_status": "UNSPECIFIED_BY_SOURCE",
            "cap_208_zero_mutation_receipt_claimed_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "diagnostic_is_source_evidence": False,
            "diagnostic_moves_formal_state": False,
            "diagnostic_mutates_source_state": False,
            "diagnostic_mutates_live_state": False,
            "diagnostic_mutates_counterpart_state": False,
            "diagnostic_mutates_relationship_state": False,
            "diagnostic_mutates_relationship_wall": False,
            "diagnostic_mutates_gates": False,
            "diagnostic_mutates_consent": False,
            "diagnostic_mutates_calibration": False,
            "diagnostic_promotes_profile": False,
            "diagnostic_executes_behavior": False,
            "measured_delta_is_behavior_probability": False,
            "measured_delta_is_consent_probability": False,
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
        item["convergence_input"] = self._decode(
            item.pop("convergence_input_json"), {}
        )
        item["convergence_diagnostic"] = self._decode(
            item.pop("convergence_diagnostic_json"), {}
        )
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"), {}
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Diagnostics"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["diagnostic_contract_status"] = "VERIFIED"
        item["numeric_threshold_policy"] = "UNSPECIFIED_BY_SOURCE"
        item["pass_fail_without_source_threshold"] = "NOT_APPLICABLE"
        item["zero_mutation_receipt_in_scope"] = False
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
    def _validate_lattice(
        value: Any,
        prefix: str,
    ) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, list) or len(value) != 10:
            return [prefix + "_lattice_requires_exactly_10_rows"]
        expected_levels = S_LEVELS if prefix == "S" else R_LEVELS
        levels = [
            str(row.get("level") or "")
            for row in value
            if isinstance(row, dict)
        ]
        if levels != expected_levels:
            errors.append(prefix + "_lattice_levels_invalid")
        for index, row in enumerate(value, start=1):
            if not isinstance(row, dict):
                errors.append(prefix + str(index) + "_prior_not_object")
                continue
            try:
                low = float(row["low"])
                central = float(row["central"])
                high = float(row["high"])
            except (KeyError, TypeError, ValueError):
                errors.append(prefix + str(index) + "_prior_invalid")
                continue
            if not 0.0 <= low <= central <= high <= 1.0:
                errors.append(prefix + str(index) + "_prior_bounds_invalid")
        for key in ("low", "central", "high"):
            try:
                values = [float(row[key]) for row in value]
            except (KeyError, TypeError, ValueError):
                continue
            if values != sorted(values):
                errors.append(prefix + "_lattice_" + key + "_not_monotonic")
        return errors

    @classmethod
    def _validate_convergence_input(
        cls,
        value: Any,
    ) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, dict):
            return ["convergence_input_not_object"]
        errors.extend(cls._validate_lattice(value.get("s_lattice"), "S"))
        errors.extend(cls._validate_lattice(value.get("r_lattice"), "R"))
        if value.get("method") != METHOD:
            errors.append("convergence_input_method_mismatch")
        if value.get("histogram_bins") != HISTOGRAM_BINS:
            errors.append("convergence_input_histogram_bins_mismatch")
        if value.get("quantiles") != list(QUANTILES):
            errors.append("convergence_input_quantiles_mismatch")
        if value.get("numeric_acceptance_threshold") is not None:
            errors.append("source_numeric_acceptance_threshold_must_be_unspecified")
        return errors

    @staticmethod
    def _expected_checkpoint_count(total: int) -> int:
        target = min(100_000, max(100, total // 10))
        return min(total, target)

    @classmethod
    def _validate_diagnostic(
        cls,
        value: Any,
        convergence_input: Any,
        total: int,
    ) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, dict):
            return ["convergence_diagnostic_not_object"]
        if value.get("method") != METHOD:
            errors.append("convergence_method_mismatch")
        if value.get("histogram_bins") != HISTOGRAM_BINS:
            errors.append("convergence_histogram_bins_mismatch")
        expected_checkpoint = cls._expected_checkpoint_count(total)
        if value.get("checkpoint_draws") != expected_checkpoint:
            errors.append("convergence_checkpoint_draw_count_mismatch")
        rows = value.get("details")
        if not isinstance(rows, list) or len(rows) != 60:
            return errors + ["convergence_details_require_exactly_60_rows"]

        priors: dict[tuple[str, str], dict[str, Any]] = {}
        if isinstance(convergence_input, dict):
            for domain, key in (("S", "s_lattice"), ("R", "r_lattice")):
                lattice = convergence_input.get(key)
                if isinstance(lattice, list):
                    for row in lattice:
                        if isinstance(row, dict):
                            priors[(domain, str(row.get("level") or ""))] = row

        expected_axis = [
            (domain, level, quantile)
            for domain, levels in (("S", S_LEVELS), ("R", R_LEVELS))
            for quantile in QUANTILES
            for level in levels
        ]
        actual_axis: list[tuple[str, str, float]] = []
        differences: list[float] = []
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append("convergence_detail_row_not_object")
                continue
            domain = str(row.get("domain") or "")
            level = str(row.get("level") or "")
            try:
                quantile = float(row.get("quantile"))
                checkpoint = float(row.get("checkpoint"))
                full = float(row.get("full"))
                difference = float(row.get("abs_difference"))
            except (TypeError, ValueError):
                errors.append("convergence_detail_numeric_field_invalid")
                continue
            actual_axis.append((domain, level, quantile))
            differences.append(difference)
            if not 0.0 <= checkpoint <= 1.0:
                errors.append("convergence_checkpoint_value_out_of_range")
            if not 0.0 <= full <= 1.0:
                errors.append("convergence_full_value_out_of_range")
            if difference < 0.0:
                errors.append("convergence_abs_difference_negative")
            if not _close(difference, abs(checkpoint - full)):
                errors.append("convergence_abs_difference_mismatch")
            prior = priors.get((domain, level))
            if prior is None:
                errors.append("convergence_detail_missing_frozen_prior")
            else:
                try:
                    low = float(prior["low"])
                    high = float(prior["high"])
                    if not low <= checkpoint <= high:
                        errors.append("convergence_checkpoint_outside_prior")
                    if not low <= full <= high:
                        errors.append("convergence_full_outside_prior")
                except (KeyError, TypeError, ValueError):
                    errors.append("convergence_detail_prior_invalid")
            if index >= len(expected_axis):
                errors.append("convergence_detail_axis_overflow")

        if len(actual_axis) == 60 and actual_axis != expected_axis:
            errors.append("convergence_detail_axis_or_order_mismatch")

        measured_max = value.get(
            "max_absolute_threshold_quantile_difference"
        )
        try:
            measured_max_value = float(measured_max)
        except (TypeError, ValueError):
            errors.append("convergence_max_difference_invalid")
        else:
            if measured_max_value < 0.0:
                errors.append("convergence_max_difference_negative")
            expected_max = max(differences) if differences else 0.0
            if not _close(measured_max_value, expected_max):
                errors.append("convergence_max_difference_mismatch")

        if len(actual_axis) == 60:
            by_group: dict[tuple[str, float], list[tuple[str, float, float]]] = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                try:
                    group_key = (
                        str(row["domain"]),
                        float(row["quantile"]),
                    )
                    by_group.setdefault(group_key, []).append(
                        (
                            str(row["level"]),
                            float(row["checkpoint"]),
                            float(row["full"]),
                        )
                    )
                except (KeyError, TypeError, ValueError):
                    continue
            for domain, levels in (("S", S_LEVELS), ("R", R_LEVELS)):
                for quantile in QUANTILES:
                    group = by_group.get((domain, quantile), [])
                    if [row[0] for row in group] != levels:
                        errors.append(
                            "convergence_group_level_order_mismatch"
                        )
                        continue
                    checkpoint_values = [row[1] for row in group]
                    full_values = [row[2] for row in group]
                    if checkpoint_values != sorted(checkpoint_values):
                        errors.append(
                            "convergence_checkpoint_levels_not_monotonic"
                        )
                    if full_values != sorted(full_values):
                        errors.append(
                            "convergence_full_levels_not_monotonic"
                        )
        return errors

    def _extract(
        self,
        seeded: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
        dependencies = (
            seeded.get("source_manifest", {})
            .get("state_basis", {})
            .get("dependencies", {})
        )
        convergence_input = {
            "s_lattice": dependencies.get("s_lattice"),
            "r_lattice": dependencies.get("r_lattice"),
            "method": METHOD,
            "histogram_bins": HISTOGRAM_BINS,
            "quantiles": list(QUANTILES),
            "checkpoint_rule": (
                "min(simulation_count, min(100000, "
                "max(100, simulation_count//10)))"
            ),
            "numeric_acceptance_threshold": None,
            "threshold_policy_status": "UNSPECIFIED_BY_SOURCE",
        }
        result = seeded.get("result") or {}
        total = int(result.get("simulation_count_actual") or 0)
        errors: list[str] = []
        if total <= 0:
            errors.append("simulation_count_not_positive")
        if total != int(seeded.get("simulation_count") or 0):
            errors.append("cap201_result_simulation_count_mismatch")
        diagnostic = result.get("convergence") or {}
        errors.extend(
            self._validate_convergence_input(convergence_input)
        )
        errors.extend(
            self._validate_diagnostic(
                diagnostic,
                convergence_input,
                total,
            )
        )
        return convergence_input, dict(diagnostic), errors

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

        convergence_input, diagnostic, errors = self._extract(seeded)
        if errors:
            raise ValueError(
                ERROR + ": convergence contract failed: "
                + ",".join(errors)
            )

        input_hash = _sha(convergence_input)
        diagnostic_hash = _sha(diagnostic)

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM naughty_test_convergence_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            expected = {
                "cap201_run_id": cap201_run_id,
                "convergence_input_sha256": input_hash,
                "convergence_diagnostic_sha256": diagnostic_hash,
                "note": note,
            }
            actual = {key: existing[key] for key in expected}
            if actual != expected:
                raise ValueError(
                    ERROR
                    + ": request_id already has a different convergence receipt"
                )
            check = self.verify_receipt(existing["receipt_id"])
            if not check["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing convergence receipt failed verification"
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
            "convergence_input_sha256": input_hash,
            "convergence_diagnostic_sha256": diagnostic_hash,
            "measured_max_absolute_threshold_quantile_difference": (
                diagnostic[
                    "max_absolute_threshold_quantile_difference"
                ]
            ),
            "numeric_acceptance_threshold": None,
            "threshold_policy_status": "UNSPECIFIED_BY_SOURCE",
            "execution_contract": {
                "verified_cap201_run_required": True,
                "checkpoint_count_rule_verified": True,
                "histogram_bin_count_verified": True,
                "exact_60_detail_rows_required": True,
                "S1_through_S10_and_R1_through_R10_verified": True,
                "quantiles_005_05_095_verified": True,
                "absolute_difference_recomputed": True,
                "maximum_difference_recomputed": True,
                "detail_values_bound_to_frozen_lattice_ranges": True,
                "numeric_acceptance_threshold_invented": False,
                "cap208_zero_mutation_claimed": False,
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
        receipt_id = "nt-convergence-" + uuid.uuid4().hex

        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO naughty_test_convergence_receipts(
                    receipt_id,relation_id,request_id,cap201_run_id,
                    dependency_receipt_id,profile_id,state_fingerprint_sha256,
                    simulation_count,test_mode,convergence_input_json,
                    convergence_input_sha256,convergence_diagnostic_json,
                    convergence_diagnostic_sha256,source_manifest_json,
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
                    _json(convergence_input),
                    input_hash,
                    _json(diagnostic),
                    diagnostic_hash,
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
                "NAUGHTY_TEST_CONVERGENCE_CHECK_CAP207",
                "naughty_test_convergence_receipt",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "cap201_run_id": cap201_run_id,
                    "simulation_count": int(result["simulation_count_actual"]),
                    "test_mode": bool(result["test_mode"]),
                    "checkpoint_draws": diagnostic["checkpoint_draws"],
                    "histogram_bins": diagnostic["histogram_bins"],
                    "max_absolute_threshold_quantile_difference": (
                        diagnostic[
                            "max_absolute_threshold_quantile_difference"
                        ]
                    ),
                    "numeric_acceptance_threshold": None,
                    "threshold_policy_status": "UNSPECIFIED_BY_SOURCE",
                    "simulation_output_is_evidence": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM naughty_test_convergence_receipts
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
            SELECT * FROM naughty_test_convergence_receipts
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
                SELECT * FROM naughty_test_convergence_receipts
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
            "convergence_input_sha256_manifest_mismatch": (
                item["convergence_input_sha256"],
                manifest.get("convergence_input_sha256"),
            ),
            "convergence_diagnostic_sha256_manifest_mismatch": (
                item["convergence_diagnostic_sha256"],
                manifest.get("convergence_diagnostic_sha256"),
            ),
            "note_mismatch": (
                item["note"],
                manifest.get("note"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)

        errors.extend(
            self._validate_convergence_input(
                item["convergence_input"]
            )
        )
        errors.extend(
            self._validate_diagnostic(
                item["convergence_diagnostic"],
                item["convergence_input"],
                int(item["simulation_count"]),
            )
        )
        if (
            _sha(item["convergence_input"])
            != item["convergence_input_sha256"]
        ):
            errors.append("convergence_input_sha256_mismatch")
        if (
            _sha(item["convergence_diagnostic"])
            != item["convergence_diagnostic_sha256"]
        ):
            errors.append("convergence_diagnostic_sha256_mismatch")
        if _sha(manifest) != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        if manifest.get("numeric_acceptance_threshold") is not None:
            errors.append("manifest_invented_numeric_acceptance_threshold")
        if (
            manifest.get("threshold_policy_status")
            != "UNSPECIFIED_BY_SOURCE"
        ):
            errors.append("manifest_threshold_policy_status_mismatch")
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
            convergence_input, diagnostic, extract_errors = self._extract(
                seeded
            )
            errors.extend(extract_errors)
            if (
                _sha(convergence_input)
                != item["convergence_input_sha256"]
            ):
                errors.append("cap201_convergence_input_mismatch")
            if (
                _sha(diagnostic)
                != item["convergence_diagnostic_sha256"]
            ):
                errors.append("cap201_convergence_diagnostic_mismatch")
            if (
                seeded["run_fingerprint"]
                != manifest.get("cap201_run_fingerprint")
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
