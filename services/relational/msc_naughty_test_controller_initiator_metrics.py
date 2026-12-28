"""CAP-206 Naughty Test controller/initiator simulation metrics reporter.

CAP-206 promotes the generic simulator's directionality, primary-initiator
mechanics, and initiator-by-rung cross-tab output into an explicit durable
receipt. The receipt is bound to a verified CAP-201 run and to the frozen
CAP-200 directionality inputs used by that run.

The generic simulator names the controller-side draw family driver.
CAP-206 preserves that source field in provenance while exposing it as
controller metrics for the recovered Learning Thor capability vocabulary.

This is model-derived reporting only. It does not mutate evidence, relationship
state, gates, consent, calibration, or simulator inputs. It does not claim the
CAP-207 convergence or CAP-208 zero-mutation capabilities.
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

from services.relational.msc_relational_simulator import (
    V31_HISTORICAL_TRANSFER_ERROR,
    require_no_unverified_v31_historical_transfer,
)


SCHEMA = "MSC-NAUGHTY-TEST-CONTROLLER-INITIATOR-METRICS-1.0"
ERROR = "MSC-NAUGHTY-TEST-CONTROLLER-INITIATOR-METRICS-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
CROSS_TAB_LABEL = (
    "GLOBAL-DIRECTIONALITY × LEVEL-ACHIEVEMENT / NOT RUNG-CONDITIONED"
)
S_LEVELS = [f"S{i}" for i in range(11)]
R_LEVELS = [f"R{i}" for i in range(11)]
DIRECTIONALITY_EVIDENCE_KEYS = {
    "raw_current_episode_counts",
    "smoothing_prior",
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


class NaughtyTestControllerInitiatorMetricsEngine:
    """Materialize and verify CAP-206 directionality metrics."""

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
                CREATE TABLE IF NOT EXISTS naughty_test_controller_initiator_metrics_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    cap201_run_id TEXT NOT NULL,
                    dependency_receipt_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    state_fingerprint_sha256 TEXT NOT NULL,
                    simulation_count INTEGER NOT NULL,
                    test_mode INTEGER NOT NULL,
                    directionality_input_json TEXT NOT NULL,
                    directionality_input_sha256 TEXT NOT NULL,
                    initiator_metrics_json TEXT NOT NULL,
                    initiator_metrics_sha256 TEXT NOT NULL,
                    controller_metrics_json TEXT NOT NULL,
                    controller_metrics_sha256 TEXT NOT NULL,
                    primary_mechanics_json TEXT NOT NULL,
                    primary_mechanics_sha256 TEXT NOT NULL,
                    initiator_cross_tab_json TEXT NOT NULL,
                    initiator_cross_tab_sha256 TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_nt_controller_initiator_metrics_scope
                    ON naughty_test_controller_initiator_metrics_receipts(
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
            "source_capability": "CAP-206",
            "audit_unit": "LT-AUDIT-MIG-206",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C08", "C07"],
            "owner": "Simulator/Directionality Reporter",
            "work_type": "SIMULATOR/UI",
            "migration_destination": "MSC Simulator Sandbox",
            "controller_source_field": "directionality.driver",
            "initiator_source_field": "directionality.initiator",
            "primary_mechanics_source_field": "primary_initiator_mechanics",
            "cross_tab_source_field": "rung_achievement.initiator_cross_tab",
            "cross_tab_label": CROSS_TAB_LABEL,
            "cap_204_global_r_distribution_redefined_here": False,
            "cap_205_global_s_distribution_redefined_here": False,
            "cap_207_convergence_claimed_here": False,
            "cap_208_zero_mutation_receipt_claimed_here": False,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "metrics_are_source_evidence": False,
            "metrics_move_formal_state": False,
            "metrics_mutate_source_state": False,
            "metrics_mutate_live_state": False,
            "metrics_mutate_counterpart_state": False,
            "metrics_mutate_relationship_state": False,
            "metrics_mutate_relationship_wall": False,
            "metrics_mutate_gates": False,
            "metrics_mutate_consent": False,
            "metrics_mutate_calibration": False,
            "metrics_promote_profile": False,
            "metrics_execute_behavior": False,
            "model_frequency_is_behavior_probability": False,
            "model_frequency_is_consent_probability": False,
            "model_frequency_is_hidden_desire_probability": False,
            "controller_label_is_relationship_authority": False,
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
        item["directionality_input"] = self._decode(
            item.pop("directionality_input_json"), {}
        )
        item["initiator_metrics"] = self._decode(
            item.pop("initiator_metrics_json"), {}
        )
        item["controller_metrics"] = self._decode(
            item.pop("controller_metrics_json"), {}
        )
        item["primary_initiator_mechanics"] = self._decode(
            item.pop("primary_mechanics_json"), {}
        )
        item["initiator_cross_tab"] = self._decode(
            item.pop("initiator_cross_tab_json"), {}
        )
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"), {}
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Directionality Reporter"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["controller_source_alias"] = "driver"
        item["convergence_in_scope"] = False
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
    def _dirichlet_summary(alpha: dict[str, Any]) -> dict[str, dict[str, float]]:
        values = {str(key): float(value) for key, value in alpha.items()}
        total = sum(values.values())
        z90 = 1.6448536269514722
        output: dict[str, dict[str, float]] = {}
        for key, value in values.items():
            mean = value / total
            variance = (
                value * (total - value)
                / (total * total * (total + 1.0))
            )
            sd = math.sqrt(max(0.0, variance))
            output[key] = {
                "alpha": value,
                "posterior_mean": mean,
                "approx_90_interval_low": max(0.0, mean - z90 * sd),
                "approx_90_interval_high": min(1.0, mean + z90 * sd),
            }
        return output

    @staticmethod
    def _beta_summary(pair: Any) -> dict[str, float]:
        a, b = float(pair[0]), float(pair[1])
        total = a + b
        mean = a / total
        variance = a * b / (total * total * (total + 1.0))
        sd = math.sqrt(max(0.0, variance))
        z90 = 1.6448536269514722
        return {
            "alpha": a,
            "beta": b,
            "posterior_mean": mean,
            "approx_90_interval_low": max(0.0, mean - z90 * sd),
            "approx_90_interval_high": min(1.0, mean + z90 * sd),
        }

    @classmethod
    def _validate_directionality_input(cls, value: Any) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, dict):
            return ["directionality_input_not_object"]

        for key in ("initiator_alpha", "controller_alpha"):
            weights = value.get(key)
            if not isinstance(weights, dict) or not weights:
                errors.append(key + "_requires_nonempty_object")
                continue
            for actor, raw in weights.items():
                if (
                    not str(actor).strip()
                    or isinstance(raw, bool)
                    or not isinstance(raw, (int, float))
                    or float(raw) <= 0
                ):
                    errors.append(key + "_requires_positive_weights")
                    break

        initiator = value.get("initiator_alpha")
        primary = str(value.get("primary_initiator") or "")
        if not primary:
            errors.append("primary_initiator_required")
        elif isinstance(initiator, dict) and primary not in initiator:
            errors.append("primary_initiator_not_in_initiator_alpha")

        mechanics = value.get("mechanics_beta")
        if not isinstance(mechanics, dict) or not mechanics:
            errors.append("mechanics_beta_requires_nonempty_object")
        else:
            for key, pair in mechanics.items():
                if (
                    not str(key).strip()
                    or not isinstance(pair, (list, tuple))
                    or len(pair) != 2
                ):
                    errors.append("mechanics_beta_invalid_pair")
                    continue
                try:
                    a, b = float(pair[0]), float(pair[1])
                except (TypeError, ValueError):
                    errors.append("mechanics_beta_non_numeric")
                    continue
                if a <= 0 or b <= 0:
                    errors.append("mechanics_beta_requires_positive_parameters")

        evidence = value.get("directionality_evidence")
        if not isinstance(evidence, dict):
            errors.append("directionality_evidence_requires_object")
        else:
            try:
                require_no_unverified_v31_historical_transfer(provenance=evidence)
            except ValueError:
                errors.append(V31_HISTORICAL_TRANSFER_ERROR)
            missing = sorted(DIRECTIONALITY_EVIDENCE_KEYS - set(evidence))
            for key in missing:
                errors.append("directionality_evidence_missing_" + key)

        if value.get("controller_source_field") != "driver_alpha":
            errors.append("controller_source_field_must_be_driver_alpha")
        return errors

    @classmethod
    def _validate_metric_group(
        cls,
        metrics: Any,
        alpha: Any,
        total: int,
        prefix: str,
    ) -> list[str]:
        errors: list[str] = []
        if not isinstance(metrics, dict):
            return [prefix + "_metrics_not_object"]
        if not isinstance(alpha, dict) or not alpha:
            return [prefix + "_alpha_not_object"]
        if set(metrics) != set(alpha):
            errors.append(prefix + "_actor_keys_mismatch")
            return errors
        expected = cls._dirichlet_summary(alpha)
        counts: list[int] = []
        frequencies: list[float] = []
        for actor in alpha:
            row = metrics.get(actor)
            if not isinstance(row, dict):
                errors.append(prefix + "_" + str(actor) + "_row_not_object")
                continue
            for field in (
                "alpha",
                "posterior_mean",
                "approx_90_interval_low",
                "approx_90_interval_high",
            ):
                if not _close(row.get(field), expected[actor][field]):
                    errors.append(
                        prefix + "_" + str(actor) + "_" + field + "_mismatch"
                    )
            count = row.get("count")
            if type(count) is not int or count < 0:
                errors.append(prefix + "_" + str(actor) + "_count_invalid")
                continue
            counts.append(count)
            try:
                frequency = float(row["model_frequency"])
            except (KeyError, TypeError, ValueError):
                errors.append(prefix + "_" + str(actor) + "_frequency_invalid")
                continue
            frequencies.append(frequency)
            expected_frequency = count / total if total else 0.0
            if not _close(frequency, expected_frequency):
                errors.append(
                    prefix + "_" + str(actor) + "_frequency_count_mismatch"
                )
            if not 0.0 <= frequency <= 1.0:
                errors.append(prefix + "_" + str(actor) + "_frequency_out_of_range")
        if len(counts) == len(alpha) and sum(counts) != total:
            errors.append(prefix + "_counts_do_not_partition_draws")
        if len(frequencies) == len(alpha) and not _close(
            sum(frequencies), 1.0 if total else 0.0
        ):
            errors.append(prefix + "_frequencies_do_not_sum_to_one")
        return errors

    @classmethod
    def _validate_primary_mechanics(
        cls,
        value: Any,
        directionality_input: dict[str, Any],
        initiator_metrics: Any,
    ) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, dict):
            return ["primary_mechanics_not_object"]
        primary = str(directionality_input.get("primary_initiator") or "")
        if value.get("initiator") != primary:
            errors.append("primary_mechanics_initiator_mismatch")
        metrics = value.get("metrics")
        frozen = directionality_input.get("mechanics_beta")
        if not isinstance(metrics, dict):
            return errors + ["primary_mechanics_metrics_not_object"]
        if not isinstance(frozen, dict) or set(metrics) != set(frozen):
            errors.append("primary_mechanics_keys_mismatch")
            return errors
        expected_draws = 0
        if isinstance(initiator_metrics, dict):
            primary_row = initiator_metrics.get(primary)
            if isinstance(primary_row, dict) and type(primary_row.get("count")) is int:
                expected_draws = primary_row["count"]
        draws = value.get("draws")
        if type(draws) is not int or draws < 0:
            errors.append("primary_mechanics_draws_invalid")
            return errors
        if draws != expected_draws:
            errors.append("primary_mechanics_draws_not_primary_initiator_count")

        evidence = directionality_input.get("directionality_evidence")
        evidence_status = (
            evidence.get("mechanics_evidence_status") or {}
            if isinstance(evidence, dict)
            else {}
        )
        for key, pair in frozen.items():
            row = metrics.get(key)
            if not isinstance(row, dict):
                errors.append("primary_mechanics_" + str(key) + "_row_not_object")
                continue
            expected = cls._beta_summary(pair)
            for field in (
                "alpha",
                "beta",
                "posterior_mean",
                "approx_90_interval_low",
                "approx_90_interval_high",
            ):
                if not _close(row.get(field), expected[field]):
                    errors.append(
                        "primary_mechanics_" + str(key) + "_" + field + "_mismatch"
                    )
            count = row.get("count")
            if type(count) is not int or count < 0 or count > draws:
                errors.append("primary_mechanics_" + str(key) + "_count_invalid")
                continue
            try:
                frequency = float(row["conditional_model_frequency"])
            except (KeyError, TypeError, ValueError):
                errors.append(
                    "primary_mechanics_" + str(key) + "_frequency_invalid"
                )
                continue
            expected_frequency = count / draws if draws else 0.0
            if not _close(frequency, expected_frequency):
                errors.append(
                    "primary_mechanics_"
                    + str(key)
                    + "_frequency_count_mismatch"
                )
            if row.get("evidence_status") != evidence_status.get(key):
                errors.append(
                    "primary_mechanics_"
                    + str(key)
                    + "_evidence_status_mismatch"
                )
        return errors

    @staticmethod
    def _validate_cross_rows(
        rows: Any,
        *,
        prefix: str,
        total: int,
        actor_count: int,
    ) -> tuple[list[str], list[int] | None]:
        errors: list[str] = []
        levels = S_LEVELS if prefix == "S" else R_LEVELS
        if not isinstance(rows, list) or len(rows) != 11:
            return [prefix + "_cross_rows_require_exactly_11_levels"], None
        if [
            str(row.get("level") or "")
            for row in rows
            if isinstance(row, dict)
        ] != levels:
            errors.append(prefix + "_cross_levels_not_exact_" + prefix + "0_" + prefix + "10")
        exact: list[int] = []
        reached: list[int] = []
        for index, row in enumerate(rows):
            level = prefix + str(index)
            if not isinstance(row, dict):
                errors.append(level + "_cross_row_not_object")
                continue
            exact_raw = row.get("exact_highest_count")
            reached_raw = row.get("reached_at_least_count")
            if type(exact_raw) is not int or type(reached_raw) is not int:
                errors.append(level + "_cross_counts_must_be_integers")
                continue
            if exact_raw < 0 or reached_raw < 0:
                errors.append(level + "_cross_count_negative")
            exact.append(exact_raw)
            reached.append(reached_raw)
            try:
                exact_frequency = float(row["exact_highest_frequency"])
                reached_frequency = float(row["reached_at_least_frequency"])
            except (KeyError, TypeError, ValueError):
                errors.append(level + "_cross_frequency_invalid")
                continue
            if not _close(exact_frequency, exact_raw / total if total else 0.0):
                errors.append(level + "_cross_exact_frequency_count_mismatch")
            if not _close(reached_frequency, reached_raw / total if total else 0.0):
                errors.append(level + "_cross_reached_frequency_count_mismatch")
        if len(exact) != 11 or len(reached) != 11:
            return errors, None
        if sum(exact) != actor_count:
            errors.append(prefix + "_cross_exact_counts_not_actor_draw_count")
        running = 0
        expected_reached = [0] * 11
        for index in range(10, -1, -1):
            running += exact[index]
            expected_reached[index] = running
        if reached != expected_reached:
            errors.append(prefix + "_cross_reached_not_cumulative_tail")
        if reached[0] != actor_count:
            errors.append(prefix + "0_cross_reached_not_actor_draw_count")
        if reached[10] != exact[10]:
            errors.append(prefix + "10_cross_reached_not_exact")
        return errors, exact

    @classmethod
    def _validate_cross_tab(
        cls,
        value: Any,
        initiator_metrics: Any,
        global_rung: Any,
        total: int,
    ) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, dict):
            return ["initiator_cross_tab_not_object"]
        if value.get("label") != CROSS_TAB_LABEL:
            errors.append("initiator_cross_tab_label_mismatch")
        if not isinstance(initiator_metrics, dict):
            return errors + ["initiator_metrics_not_object_for_cross_tab"]
        actor_keys = set(initiator_metrics)
        aggregates: dict[str, list[int]] = {
            "s": [0] * 11,
            "r": [0] * 11,
        }
        for domain, prefix in (("s", "S"), ("r", "R")):
            mapping = value.get(domain)
            if not isinstance(mapping, dict):
                errors.append(domain + "_initiator_cross_tab_not_object")
                continue
            if set(mapping) != actor_keys:
                errors.append(domain + "_initiator_cross_tab_actor_keys_mismatch")
                continue
            for actor in sorted(actor_keys):
                actor_row = initiator_metrics.get(actor) or {}
                actor_count = actor_row.get("count")
                if type(actor_count) is not int:
                    errors.append(domain + "_" + actor + "_initiator_count_invalid")
                    continue
                row_errors, exact = cls._validate_cross_rows(
                    mapping.get(actor),
                    prefix=prefix,
                    total=total,
                    actor_count=actor_count,
                )
                errors.extend(domain + "_" + actor + "_" + item for item in row_errors)
                if exact is not None:
                    for index, count in enumerate(exact):
                        aggregates[domain][index] += count

        if isinstance(global_rung, dict):
            for domain, prefix in (("s", "S"), ("r", "R")):
                rows = global_rung.get(domain)
                if not isinstance(rows, list) or len(rows) != 11:
                    errors.append(domain + "_global_distribution_missing_for_cross_tab")
                    continue
                try:
                    global_exact = [
                        int(row["exact_highest_count"])
                        for row in rows
                    ]
                except (KeyError, TypeError, ValueError):
                    errors.append(domain + "_global_distribution_counts_invalid")
                    continue
                if aggregates[domain] != global_exact:
                    errors.append(domain + "_cross_tab_does_not_sum_to_global_distribution")
                levels = [
                    str(row.get("level") or "")
                    for row in rows
                    if isinstance(row, dict)
                ]
                expected_levels = S_LEVELS if prefix == "S" else R_LEVELS
                if levels != expected_levels:
                    errors.append(domain + "_global_distribution_levels_invalid")
        return errors

    @classmethod
    def _validate_components(
        cls,
        *,
        directionality_input: Any,
        initiator_metrics: Any,
        controller_metrics: Any,
        primary_mechanics: Any,
        cross_tab: Any,
        total: int,
        global_rung: Any = None,
    ) -> list[str]:
        errors = cls._validate_directionality_input(directionality_input)
        if not isinstance(directionality_input, dict):
            return errors
        errors.extend(
            cls._validate_metric_group(
                initiator_metrics,
                directionality_input.get("initiator_alpha"),
                total,
                "initiator",
            )
        )
        errors.extend(
            cls._validate_metric_group(
                controller_metrics,
                directionality_input.get("controller_alpha"),
                total,
                "controller",
            )
        )
        errors.extend(
            cls._validate_primary_mechanics(
                primary_mechanics,
                directionality_input,
                initiator_metrics,
            )
        )
        errors.extend(
            cls._validate_cross_tab(
                cross_tab,
                initiator_metrics,
                global_rung,
                total,
            )
        )
        return errors

    def _extract(
        self,
        seeded: dict[str, Any],
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        list[str],
    ]:
        errors: list[str] = []
        dependencies = (
            seeded.get("source_manifest", {})
            .get("state_basis", {})
            .get("dependencies", {})
        )
        directionality_input = {
            "initiator_alpha": dependencies.get("initiator_alpha"),
            "controller_alpha": dependencies.get("driver_alpha"),
            "controller_source_field": "driver_alpha",
            "primary_initiator": dependencies.get("primary_initiator"),
            "mechanics_beta": dependencies.get("mechanics_beta"),
            "directionality_evidence": dependencies.get(
                "directionality_evidence"
            ),
        }
        result = seeded.get("result") or {}
        total = int(result.get("simulation_count_actual") or 0)
        if total <= 0:
            errors.append("simulation_count_not_positive")
        if total != int(seeded.get("simulation_count") or 0):
            errors.append("cap201_result_simulation_count_mismatch")

        directionality = result.get("directionality") or {}
        initiator_metrics = directionality.get("initiator") or {}
        controller_metrics = directionality.get("driver") or {}
        if directionality.get("sampled_separately") is not True:
            errors.append("initiator_controller_not_sampled_separately")
        if (
            directionality.get("evidence_basis")
            != directionality_input["directionality_evidence"]
        ):
            errors.append("directionality_evidence_basis_mismatch")

        primary_mechanics = result.get("primary_initiator_mechanics") or {}
        rung_achievement = result.get("rung_achievement") or {}
        cross_tab = rung_achievement.get("initiator_cross_tab") or {}
        errors.extend(
            self._validate_components(
                directionality_input=directionality_input,
                initiator_metrics=initiator_metrics,
                controller_metrics=controller_metrics,
                primary_mechanics=primary_mechanics,
                cross_tab=cross_tab,
                total=total,
                global_rung=rung_achievement,
            )
        )
        return (
            directionality_input,
            dict(initiator_metrics),
            dict(controller_metrics),
            dict(primary_mechanics),
            dict(cross_tab),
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

        (
            directionality_input,
            initiator_metrics,
            controller_metrics,
            primary_mechanics,
            cross_tab,
            errors,
        ) = self._extract(seeded)
        if errors:
            raise ValueError(
                ERROR + ": controller/initiator metrics contract failed: "
                + ",".join(errors)
            )

        hashes = {
            "directionality_input_sha256": _sha(directionality_input),
            "initiator_metrics_sha256": _sha(initiator_metrics),
            "controller_metrics_sha256": _sha(controller_metrics),
            "primary_mechanics_sha256": _sha(primary_mechanics),
            "initiator_cross_tab_sha256": _sha(cross_tab),
        }

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT *
                FROM naughty_test_controller_initiator_metrics_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            expected = {
                "cap201_run_id": cap201_run_id,
                **hashes,
                "note": note,
            }
            actual = {key: existing[key] for key in expected}
            if actual != expected:
                raise ValueError(
                    ERROR
                    + ": request_id already has different controller/initiator metrics"
                )
            check = self.verify_receipt(existing["receipt_id"])
            if not check["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing controller/initiator metrics receipt failed verification"
                )
            existing["verification"] = check
            existing["deduplicated"] = True
            return existing

        result = seeded["result"]
        rung_achievement = result.get("rung_achievement") or {}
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
            **hashes,
            "global_s_distribution_sha256": _sha(
                rung_achievement.get("s") or []
            ),
            "global_r_distribution_sha256": _sha(
                rung_achievement.get("r") or []
            ),
            "directionality_evidence_sha256": _sha(
                directionality_input["directionality_evidence"]
            ),
            "execution_contract": {
                "verified_cap201_run_required": True,
                "frozen_initiator_and_controller_priors_bound": True,
                "controller_source_field_is_driver_alpha": True,
                "initiator_and_controller_counts_partition_draws": True,
                "initiator_and_controller_sampled_separately": True,
                "primary_initiator_mechanics_bound_to_primary_draws": True,
                "cross_tab_axis_is_global_directionality_by_level_achievement": True,
                "cross_tab_is_not_rung_conditioned": True,
                "cross_tab_actor_counts_sum_to_global_rung_distributions": True,
                "cap204_global_r_distribution_redefined": False,
                "cap205_global_s_distribution_redefined": False,
                "cap207_convergence_claimed": False,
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
        receipt_id = "nt-directionality-" + uuid.uuid4().hex

        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO naughty_test_controller_initiator_metrics_receipts(
                    receipt_id,relation_id,request_id,cap201_run_id,
                    dependency_receipt_id,profile_id,state_fingerprint_sha256,
                    simulation_count,test_mode,directionality_input_json,
                    directionality_input_sha256,initiator_metrics_json,
                    initiator_metrics_sha256,controller_metrics_json,
                    controller_metrics_sha256,primary_mechanics_json,
                    primary_mechanics_sha256,initiator_cross_tab_json,
                    initiator_cross_tab_sha256,source_manifest_json,
                    source_manifest_sha256,receipt_fingerprint,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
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
                    _json(directionality_input),
                    hashes["directionality_input_sha256"],
                    _json(initiator_metrics),
                    hashes["initiator_metrics_sha256"],
                    _json(controller_metrics),
                    hashes["controller_metrics_sha256"],
                    _json(primary_mechanics),
                    hashes["primary_mechanics_sha256"],
                    _json(cross_tab),
                    hashes["initiator_cross_tab_sha256"],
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
                "NAUGHTY_TEST_CONTROLLER_INITIATOR_METRICS_CAP206",
                "naughty_test_controller_initiator_metrics_receipt",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "cap201_run_id": cap201_run_id,
                    "simulation_count": int(result["simulation_count_actual"]),
                    "test_mode": bool(result["test_mode"]),
                    "initiator_actor_count": len(initiator_metrics),
                    "controller_actor_count": len(controller_metrics),
                    "controller_source_alias": "driver",
                    "cross_tab_label": CROSS_TAB_LABEL,
                    "simulation_output_is_evidence": False,
                },
            )
            row = con.execute(
                """
                SELECT *
                FROM naughty_test_controller_initiator_metrics_receipts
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
            SELECT *
            FROM naughty_test_controller_initiator_metrics_receipts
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
                SELECT *
                FROM naughty_test_controller_initiator_metrics_receipts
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
            "directionality_input_sha256_manifest_mismatch": (
                item["directionality_input_sha256"],
                manifest.get("directionality_input_sha256"),
            ),
            "initiator_metrics_sha256_manifest_mismatch": (
                item["initiator_metrics_sha256"],
                manifest.get("initiator_metrics_sha256"),
            ),
            "controller_metrics_sha256_manifest_mismatch": (
                item["controller_metrics_sha256"],
                manifest.get("controller_metrics_sha256"),
            ),
            "primary_mechanics_sha256_manifest_mismatch": (
                item["primary_mechanics_sha256"],
                manifest.get("primary_mechanics_sha256"),
            ),
            "initiator_cross_tab_sha256_manifest_mismatch": (
                item["initiator_cross_tab_sha256"],
                manifest.get("initiator_cross_tab_sha256"),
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
            self._validate_components(
                directionality_input=item["directionality_input"],
                initiator_metrics=item["initiator_metrics"],
                controller_metrics=item["controller_metrics"],
                primary_mechanics=item["primary_initiator_mechanics"],
                cross_tab=item["initiator_cross_tab"],
                total=int(item["simulation_count"]),
            )
        )
        hash_checks = (
            ("directionality_input", "directionality_input_sha256"),
            ("initiator_metrics", "initiator_metrics_sha256"),
            ("controller_metrics", "controller_metrics_sha256"),
            ("primary_initiator_mechanics", "primary_mechanics_sha256"),
            ("initiator_cross_tab", "initiator_cross_tab_sha256"),
        )
        for value_key, hash_key in hash_checks:
            if _sha(item[value_key]) != item[hash_key]:
                errors.append(hash_key + "_mismatch")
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
            (
                directionality_input,
                initiator_metrics,
                controller_metrics,
                primary_mechanics,
                cross_tab,
                extract_errors,
            ) = self._extract(seeded)
            errors.extend(extract_errors)
            expected_values = {
                "directionality_input_sha256": _sha(directionality_input),
                "initiator_metrics_sha256": _sha(initiator_metrics),
                "controller_metrics_sha256": _sha(controller_metrics),
                "primary_mechanics_sha256": _sha(primary_mechanics),
                "initiator_cross_tab_sha256": _sha(cross_tab),
            }
            for key, expected in expected_values.items():
                if item[key] != expected:
                    errors.append("cap201_" + key + "_mismatch")
            if (
                seeded["run_fingerprint"]
                != manifest.get("cap201_run_fingerprint")
            ):
                errors.append("cap201_run_fingerprint_mismatch")
            rung = seeded.get("result", {}).get("rung_achievement") or {}
            if _sha(rung.get("s") or []) != manifest.get(
                "global_s_distribution_sha256"
            ):
                errors.append("cap201_global_s_distribution_mismatch")
            if _sha(rung.get("r") or []) != manifest.get(
                "global_r_distribution_sha256"
            ):
                errors.append("cap201_global_r_distribution_mismatch")
        except (KeyError, TypeError, ValueError):
            errors.append("cap201_run_missing_or_invalid")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "receipt_id": receipt_id,
            "errors": errors,
        }
