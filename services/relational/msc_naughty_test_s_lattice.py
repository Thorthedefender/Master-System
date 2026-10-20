"""CAP-203 Naughty Test full-band S lattice.

CAP-203 promotes the S-threshold lattice already produced by the generic
simulator into an explicit, verifiable capability receipt. It binds the frozen
CAP-200 S1..S10 priors to the verified CAP-201 threshold-lattice output and
proves ordered full-band coverage without claiming CAP-205 rung-achievement
distribution parity.

The receipt is model-derived only. It cannot mutate source evidence, live
relationship state, gates, consent, calibration, or behavior.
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
from services.relational.msc_relational_simulator import THRESHOLD_SAMPLER


SCHEMA = "MSC-NAUGHTY-TEST-S-LATTICE-1.0"
ERROR = "MSC-NAUGHTY-TEST-S-LATTICE-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
S_LEVELS = [f"S{i}" for i in range(1, 11)]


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


class NaughtyTestSLatticeEngine:
    """Materialize and verify the CAP-203 full-band S threshold lattice."""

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
                CREATE TABLE IF NOT EXISTS naughty_test_s_lattice_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    cap201_run_id TEXT NOT NULL,
                    dependency_receipt_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    state_fingerprint_sha256 TEXT NOT NULL,
                    sampler TEXT NOT NULL,
                    simulation_count INTEGER NOT NULL,
                    test_mode INTEGER NOT NULL,
                    s_lattice_json TEXT NOT NULL,
                    s_lattice_sha256 TEXT NOT NULL,
                    s_summary_json TEXT NOT NULL,
                    s_summary_sha256 TEXT NOT NULL,
                    s_gap_summary_json TEXT NOT NULL,
                    s_gap_summary_sha256 TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_nt_s_lattice_scope
                    ON naughty_test_s_lattice_receipts(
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
            "source_capability": "CAP-203",
            "audit_unit": "LT-AUDIT-MIG-203",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT_LINEAGE",
            "source_evidence": ["C08 lineage"],
            "owner": "Simulator/Outcome Lattice",
            "work_type": "SIMULATOR",
            "migration_destination": "MSC Simulator Sandbox",
            "lattice_domain": "S",
            "required_levels": list(S_LEVELS),
            "required_level_count": 10,
            "sampler": THRESHOLD_SAMPLER,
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
            "s_lattice_output_is_source_evidence": False,
            "s_lattice_output_moves_formal_state": False,
            "s_lattice_output_mutates_source_state": False,
            "s_lattice_output_mutates_live_state": False,
            "s_lattice_output_mutates_counterpart_state": False,
            "s_lattice_output_mutates_relationship_state": False,
            "s_lattice_output_mutates_relationship_wall": False,
            "s_lattice_output_mutates_gates": False,
            "s_lattice_output_mutates_consent": False,
            "s_lattice_output_mutates_calibration": False,
            "s_lattice_output_promotes_profile": False,
            "s_lattice_output_executes_behavior": False,
            "threshold_position_is_behavior_probability": False,
            "threshold_position_is_consent_probability": False,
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
        item["s_lattice"] = self._decode(item.pop("s_lattice_json"), [])
        item["s_summary"] = self._decode(item.pop("s_summary_json"), [])
        item["s_gap_summary"] = self._decode(
            item.pop("s_gap_summary_json"),
            [],
        )
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Outcome Lattice"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["rung_achievement_distribution_in_scope"] = False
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
    def _validate_source_lattice(rows: Any) -> list[str]:
        errors: list[str] = []
        if not isinstance(rows, list) or len(rows) != 10:
            return ["s_lattice_must_have_exactly_10_rows"]
        levels = [str(row.get("level") or "") for row in rows if isinstance(row, dict)]
        if levels != S_LEVELS:
            errors.append("s_lattice_levels_not_exact_S1_S10")
        for index, row in enumerate(rows, start=1):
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
                values = [float(row[key]) for row in rows]
            except (KeyError, TypeError, ValueError):
                continue
            if values != sorted(values):
                errors.append(f"s_lattice_{key}_not_monotonic")
        return errors

    @staticmethod
    def _validate_summary(
        source_rows: list[dict[str, Any]],
        summary: Any,
    ) -> list[str]:
        errors: list[str] = []
        if not isinstance(summary, list) or len(summary) != 10:
            return ["s_summary_must_have_exactly_10_rows"]
        levels = [str(row.get("level") or "") for row in summary if isinstance(row, dict)]
        if levels != S_LEVELS:
            errors.append("s_summary_levels_not_exact_S1_S10")
        for index, row in enumerate(summary):
            if not isinstance(row, dict):
                errors.append(f"S{index + 1}_summary_not_object")
                continue
            prior = row.get("prior")
            source = source_rows[index] if index < len(source_rows) else {}
            expected_prior = {
                "low": float(source.get("low")),
                "central": float(source.get("central")),
                "high": float(source.get("high")),
            }
            if prior != expected_prior:
                errors.append(f"S{index + 1}_summary_prior_mismatch")
            try:
                p05 = float(row["p05"])
                median = float(row["median"])
                p95 = float(row["p95"])
                mean = float(row["mean"])
            except (KeyError, TypeError, ValueError):
                errors.append(f"S{index + 1}_summary_missing_numeric_fields")
                continue
            if not 0.0 <= p05 <= median <= p95 <= 1.0:
                errors.append(f"S{index + 1}_summary_quantiles_invalid")
            if not 0.0 <= mean <= 1.0:
                errors.append(f"S{index + 1}_summary_mean_invalid")
        for key in ("mean", "p05", "median", "p95"):
            try:
                values = [float(row[key]) for row in summary]
            except (KeyError, TypeError, ValueError):
                continue
            if values != sorted(values):
                errors.append(f"s_summary_{key}_not_monotonic")
        return errors

    @staticmethod
    def _validate_gaps(gaps: Any) -> list[str]:
        errors: list[str] = []
        if not isinstance(gaps, list) or len(gaps) != 9:
            return ["s_gap_summary_must_have_exactly_9_rows"]
        expected = [f"S{i}→S{i + 1}" for i in range(1, 10)]
        actual = [
            str(row.get("gap") or "")
            for row in gaps
            if isinstance(row, dict)
        ]
        if actual != expected:
            errors.append("s_gap_summary_not_adjacent_S1_S10")
        return errors

    def _extract(
        self,
        seeded: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
        errors: list[str] = []
        state_basis = (
            seeded.get("source_manifest", {})
            .get("state_basis", {})
        )
        dependencies = state_basis.get("dependencies") or {}
        source_lattice = dependencies.get("s_lattice")
        result = seeded.get("result") or {}
        threshold = result.get("threshold_lattice") or {}
        summary = threshold.get("s")
        gaps = threshold.get("s_adjacent_gaps")
        source_errors = self._validate_source_lattice(source_lattice)
        errors.extend(source_errors)
        if (
            not source_errors
            and isinstance(source_lattice, list)
            and len(source_lattice) == 10
        ):
            errors.extend(self._validate_summary(source_lattice, summary))
        else:
            errors.append("s_summary_not_verifiable_without_valid_source_lattice")
        errors.extend(self._validate_gaps(gaps))
        if result.get("sampler") != THRESHOLD_SAMPLER:
            errors.append("unexpected_threshold_sampler")
        if threshold.get("shared_percentile_per_draw") is not True:
            errors.append("shared_percentile_per_draw_not_true")
        if threshold.get("monotonicity_pass") is not True:
            errors.append("threshold_lattice_monotonicity_failed")
        return (
            list(source_lattice or []),
            list(summary or []),
            list(gaps or []),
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
            raise ValueError(ERROR + ": CAP-201 run belongs to another relation")
        verification = self.seeded_monte_carlo.verify_run(cap201_run_id)
        if not verification["ok"]:
            raise ValueError(
                ERROR + ": CAP-201 run failed verification: "
                + ",".join(verification["errors"])
            )
        source_lattice, summary, gaps, errors = self._extract(seeded)
        if errors:
            raise ValueError(
                ERROR + ": full-band S lattice contract failed: "
                + ",".join(errors)
            )

        source_hash = _sha(source_lattice)
        summary_hash = _sha(summary)
        gap_hash = _sha(gaps)
        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM naughty_test_s_lattice_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            expected = {
                "cap201_run_id": cap201_run_id,
                "s_lattice_sha256": source_hash,
                "s_summary_sha256": summary_hash,
                "s_gap_summary_sha256": gap_hash,
                "note": note,
            }
            actual = {key: existing[key] for key in expected}
            if actual != expected:
                raise ValueError(
                    ERROR + ": request_id already has a different S-lattice receipt"
                )
            check = self.verify_receipt(existing["receipt_id"])
            if not check["ok"]:
                raise RuntimeError(
                    ERROR + ": existing S-lattice receipt failed verification"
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
            "sampler": result["sampler"],
            "simulation_count": int(result["simulation_count_actual"]),
            "test_mode": bool(result["test_mode"]),
            "required_levels": list(S_LEVELS),
            "s_lattice_sha256": source_hash,
            "s_summary_sha256": summary_hash,
            "s_gap_summary_sha256": gap_hash,
            "execution_contract": {
                "verified_cap201_run_required": True,
                "full_S1_through_S10_source_lattice_required": True,
                "source_low_central_high_monotonic": True,
                "summary_mean_p05_median_p95_monotonic": True,
                "shared_percentile_per_draw_required": True,
                "threshold_monotonicity_pass_required": True,
                "rung_achievement_distribution_claimed": False,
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
        receipt_id = "nt-slattice-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO naughty_test_s_lattice_receipts(
                    receipt_id,relation_id,request_id,cap201_run_id,
                    dependency_receipt_id,profile_id,state_fingerprint_sha256,
                    sampler,simulation_count,test_mode,s_lattice_json,
                    s_lattice_sha256,s_summary_json,s_summary_sha256,
                    s_gap_summary_json,s_gap_summary_sha256,
                    source_manifest_json,source_manifest_sha256,
                    receipt_fingerprint,note,created_at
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
                    result["sampler"],
                    int(result["simulation_count_actual"]),
                    int(bool(result["test_mode"])),
                    _json(source_lattice),
                    source_hash,
                    _json(summary),
                    summary_hash,
                    _json(gaps),
                    gap_hash,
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
                "NAUGHTY_TEST_S_LATTICE_CAP203",
                "naughty_test_s_lattice_receipt",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "cap201_run_id": cap201_run_id,
                    "dependency_receipt_id": seeded["dependency_receipt_id"],
                    "profile_id": seeded["profile_id"],
                    "simulation_count": int(result["simulation_count_actual"]),
                    "test_mode": bool(result["test_mode"]),
                    "levels": list(S_LEVELS),
                    "sampler": result["sampler"],
                    "rung_achievement_distribution_claimed": False,
                    "simulation_output_is_evidence": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM naughty_test_s_lattice_receipts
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
            SELECT * FROM naughty_test_s_lattice_receipts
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
                SELECT * FROM naughty_test_s_lattice_receipts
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
            "sampler_mismatch": (item["sampler"], manifest.get("sampler")),
            "simulation_count_mismatch": (
                item["simulation_count"],
                manifest.get("simulation_count"),
            ),
            "test_mode_mismatch": (item["test_mode"], manifest.get("test_mode")),
            "s_lattice_sha256_manifest_mismatch": (
                item["s_lattice_sha256"],
                manifest.get("s_lattice_sha256"),
            ),
            "s_summary_sha256_manifest_mismatch": (
                item["s_summary_sha256"],
                manifest.get("s_summary_sha256"),
            ),
            "s_gap_summary_sha256_manifest_mismatch": (
                item["s_gap_summary_sha256"],
                manifest.get("s_gap_summary_sha256"),
            ),
            "note_mismatch": (item["note"], manifest.get("note")),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)

        source_errors = self._validate_source_lattice(item["s_lattice"])
        errors.extend(source_errors)
        if not source_errors:
            errors.extend(
                self._validate_summary(
                    item["s_lattice"],
                    item["s_summary"],
                )
            )
        else:
            errors.append(
                "s_summary_not_verifiable_without_valid_source_lattice"
            )
        errors.extend(self._validate_gaps(item["s_gap_summary"]))
        if item["sampler"] != THRESHOLD_SAMPLER:
            errors.append("unexpected_threshold_sampler")
        if _sha(item["s_lattice"]) != item["s_lattice_sha256"]:
            errors.append("s_lattice_sha256_mismatch")
        if _sha(item["s_summary"]) != item["s_summary_sha256"]:
            errors.append("s_summary_sha256_mismatch")
        if _sha(item["s_gap_summary"]) != item["s_gap_summary_sha256"]:
            errors.append("s_gap_summary_sha256_mismatch")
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
            source_lattice, summary, gaps, extract_errors = self._extract(seeded)
            errors.extend(extract_errors)
            if _sha(source_lattice) != item["s_lattice_sha256"]:
                errors.append("cap201_source_lattice_mismatch")
            if _sha(summary) != item["s_summary_sha256"]:
                errors.append("cap201_s_summary_mismatch")
            if _sha(gaps) != item["s_gap_summary_sha256"]:
                errors.append("cap201_s_gap_summary_mismatch")
            if seeded["run_fingerprint"] != manifest.get("cap201_run_fingerprint"):
                errors.append("cap201_run_fingerprint_mismatch")
        except (KeyError, ValueError):
            errors.append("cap201_run_missing")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "receipt_id": receipt_id,
            "errors": errors,
        }
