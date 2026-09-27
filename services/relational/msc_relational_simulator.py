"""Generic V2.2 uncertainty simulator for MSC Relational Calibration.

The simulator propagates model/calibration uncertainty. Its frequencies are
NEVER probabilities of another person's behavior, consent, desire, reunion,
sexual activity, or relationship outcome.

Production-valid full runs execute exactly 1,000,000 draws. Tests may request a
smaller count only with test_mode=True, which is explicitly non-release-valid.
"""
from __future__ import annotations

import hashlib
import math
import random
from typing import Any

SCHEMA = "MSC-RELATIONAL-SIMULATOR-2.2"
SIMULATION_COUNT_REQUIRED = 1_000_000
THRESHOLD_SAMPLER = "MONOTONIC_RANK_CORRELATED_LATTICE"
SEED_POLICY = "DETERMINISTIC_EVIDENCE_HASH"

DEFAULT_S_LATTICE = [
    {"level": "S1", "central": 0.10, "low": 0.06, "high": 0.15},
    {"level": "S2", "central": 0.18, "low": 0.11, "high": 0.27},
    {"level": "S3", "central": 0.29, "low": 0.18, "high": 0.41},
    {"level": "S4", "central": 0.41, "low": 0.27, "high": 0.55},
    {"level": "S5", "central": 0.55, "low": 0.42, "high": 0.66},
    {"level": "S6", "central": 0.65, "low": 0.50, "high": 0.78},
    {"level": "S7", "central": 0.74, "low": 0.57, "high": 0.86},
    {"level": "S8", "central": 0.82, "low": 0.64, "high": 0.92},
    {"level": "S9", "central": 0.90, "low": 0.72, "high": 0.97},
    {"level": "S10", "central": 0.97, "low": 0.80, "high": 1.00},
]


def evidence_seed(evidence_fingerprint: str, *, namespace: str = "MSC-V2.2") -> int:
    raw = f"{namespace}\n{str(evidence_fingerprint or '').strip()}".encode("utf-8")
    digest = hashlib.sha256(raw).digest()
    return int.from_bytes(digest[:8], "big", signed=False)


def _piecewise_quantile(prior: dict[str, Any], u: float) -> float:
    low = float(prior["low"])
    central = float(prior["central"])
    high = float(prior["high"])
    if not (0.0 <= low <= central <= high <= 1.0):
        raise ValueError("lattice prior must satisfy 0 <= low <= central <= high <= 1")
    if u <= 0.5:
        return low + (central - low) * (u / 0.5)
    return central + (high - central) * ((u - 0.5) / 0.5)


def _validate_lattice(priors: list[dict[str, Any]]) -> None:
    if not priors:
        raise ValueError("threshold lattice cannot be empty")
    for item in priors:
        _piecewise_quantile(item, 0.5)
    for key in ("low", "central", "high"):
        values = [float(item[key]) for item in priors]
        if values != sorted(values):
            raise ValueError(f"lattice {key} values must be monotonic")


def _categorical(rng: random.Random, weights: dict[str, float]) -> str:
    cleaned = [(str(k), max(0.0, float(v))) for k, v in weights.items()]
    total = sum(v for _, v in cleaned)
    if total <= 0:
        raise ValueError("categorical weights must have positive mass")
    x = rng.random() * total
    acc = 0.0
    for key, value in cleaned:
        acc += value
        if x <= acc:
            return key
    return cleaned[-1][0]


def _posterior_mean_weights(alpha: dict[str, float]) -> dict[str, float]:
    values = {str(k): max(0.0, float(v)) for k, v in alpha.items()}
    total = sum(values.values())
    if total <= 0:
        raise ValueError("Dirichlet alpha must have positive mass")
    return {key: value / total for key, value in values.items()}


def _beta_mean(pair: list[float] | tuple[float, float]) -> float:
    if len(pair) != 2:
        raise ValueError("beta prior must contain [alpha,beta]")
    a, b = float(pair[0]), float(pair[1])
    if a <= 0 or b <= 0:
        raise ValueError("beta parameters must be positive")
    return a / (a + b)


def _highest_level(score: float, thresholds: list[float], prefix: str) -> int:
    level = 0
    for index, threshold in enumerate(thresholds, start=1):
        if score >= threshold:
            level = index
        else:
            break
    return level


def _distribution_table(exact_counts: list[int], prefix: str, total: int) -> list[dict[str, Any]]:
    cumulative = [0] * len(exact_counts)
    running = 0
    for index in range(len(exact_counts) - 1, -1, -1):
        running += exact_counts[index]
        cumulative[index] = running
    return [
        {
            "level": f"{prefix}{index}",
            "exact_highest_count": int(exact_counts[index]),
            "exact_highest_frequency": exact_counts[index] / total,
            "reached_at_least_count": int(cumulative[index]),
            "reached_at_least_frequency": cumulative[index] / total,
        }
        for index in range(len(exact_counts))
    ]


def run_full_simulation(
    *,
    evidence_fingerprint: str,
    s_lattice: list[dict[str, Any]] | None = None,
    r_lattice: list[dict[str, Any]] | None = None,
    initiator_alpha: dict[str, float] | None = None,
    driver_alpha: dict[str, float] | None = None,
    t_init_mechanics_beta: dict[str, list[float]] | None = None,
    s_output_beta: list[float] | tuple[float, float] = (2.0, 8.0),
    r_output_beta: list[float] | tuple[float, float] = (4.0, 4.0),
    historical_frontiers: dict[str, Any] | None = None,
    current_frontiers: dict[str, Any] | None = None,
    gate_state: dict[str, Any] | None = None,
    simulation_count: int = SIMULATION_COUNT_REQUIRED,
    test_mode: bool = False,
) -> dict[str, Any]:
    if simulation_count <= 0:
        raise ValueError("simulation_count must be positive")
    if not test_mode and simulation_count != SIMULATION_COUNT_REQUIRED:
        raise ValueError(
            f"production full run requires exactly {SIMULATION_COUNT_REQUIRED} draws"
        )

    s_priors = [dict(item) for item in (s_lattice or DEFAULT_S_LATTICE)]
    _validate_lattice(s_priors)
    if r_lattice is None:
        # Generic R lattice defaults to the same ordered uncertainty geometry.
        # Relation-specific calibration should replace it with persisted R priors.
        r_priors = [
            {
                "level": f"R{index}",
                "low": item["low"],
                "central": item["central"],
                "high": item["high"],
            }
            for index, item in enumerate(s_priors, start=1)
        ]
    else:
        r_priors = [dict(item) for item in r_lattice]
    _validate_lattice(r_priors)

    initiator_alpha = initiator_alpha or {
        "ACTOR_A_INIT": 1.0,
        "ACTOR_B_INIT": 1.0,
        "MUTUAL": 1.0,
    }
    driver_alpha = driver_alpha or dict(initiator_alpha)
    initiator_weights = _posterior_mean_weights(initiator_alpha)
    driver_weights = _posterior_mean_weights(driver_alpha)

    mechanics = t_init_mechanics_beta or {
        "observable_response": [1.0, 1.0],
        "same_domain_reciprocity": [1.0, 1.0],
        "voluntary_sustain": [1.0, 1.0],
        "independent_reinitiation": [1.0, 1.0],
        "self_generated_escalation": [1.0, 1.0],
    }
    mechanic_means = {key: _beta_mean(value) for key, value in mechanics.items()}

    seed = evidence_seed(evidence_fingerprint)
    rng = random.Random(seed)
    s_means = [0.0] * len(s_priors)
    r_means = [0.0] * len(r_priors)
    monotonic_draws = 0
    initiator_counts = {key: 0 for key in initiator_weights}
    driver_counts = {key: 0 for key in driver_weights}
    mechanic_counts = {key: 0 for key in mechanic_means}
    primary_initiator = next(iter(initiator_weights))
    primary_initiator_draws = 0

    s_exact = [0] * (len(s_priors) + 1)
    r_exact = [0] * (len(r_priors) + 1)
    s_a, s_b = float(s_output_beta[0]), float(s_output_beta[1])
    r_a, r_b = float(r_output_beta[0]), float(r_output_beta[1])
    if min(s_a, s_b, r_a, r_b) <= 0:
        raise ValueError("output beta parameters must be positive")

    for _ in range(simulation_count):
        # One percentile is propagated through every rung to preserve rank
        # correlation and semantic ordering.
        u = rng.random()
        s_thresholds = [_piecewise_quantile(item, u) for item in s_priors]
        r_thresholds = [_piecewise_quantile(item, u) for item in r_priors]
        if all(
            s_thresholds[i] <= s_thresholds[i + 1]
            for i in range(len(s_thresholds) - 1)
        ) and all(
            r_thresholds[i] <= r_thresholds[i + 1]
            for i in range(len(r_thresholds) - 1)
        ):
            monotonic_draws += 1
        for i, value in enumerate(s_thresholds):
            s_means[i] += value
        for i, value in enumerate(r_thresholds):
            r_means[i] += value

        initiator = _categorical(rng, initiator_weights)
        driver = _categorical(rng, driver_weights)
        initiator_counts[initiator] += 1
        driver_counts[driver] += 1

        if initiator == primary_initiator:
            primary_initiator_draws += 1
            for key, p in mechanic_means.items():
                if rng.random() < p:
                    mechanic_counts[key] += 1

        s_score = rng.betavariate(s_a, s_b)
        r_score = rng.betavariate(r_a, r_b)
        s_exact[_highest_level(s_score, s_thresholds, "S")] += 1
        r_exact[_highest_level(r_score, r_thresholds, "R")] += 1

    def lattice_summary(priors: list[dict[str, Any]], means: list[float]) -> list[dict[str, Any]]:
        rows = []
        for index, item in enumerate(priors):
            rows.append(
                {
                    "level": str(item.get("level") or index + 1),
                    "mean": means[index] / simulation_count,
                    "p05": _piecewise_quantile(item, 0.05),
                    "median": _piecewise_quantile(item, 0.5),
                    "p95": _piecewise_quantile(item, 0.95),
                    "prior": {
                        "low": float(item["low"]),
                        "central": float(item["central"]),
                        "high": float(item["high"]),
                    },
                }
            )
        return rows

    release_valid = (
        simulation_count == SIMULATION_COUNT_REQUIRED
        and monotonic_draws == simulation_count
        and not test_mode
    )
    return {
        "schema": SCHEMA,
        "release_valid": release_valid,
        "test_mode": bool(test_mode),
        "simulation_count_required": SIMULATION_COUNT_REQUIRED,
        "simulation_count_actual": simulation_count,
        "sampler": THRESHOLD_SAMPLER,
        "seed_policy": SEED_POLICY,
        "seed": seed,
        "evidence_fingerprint_sha256": hashlib.sha256(
            str(evidence_fingerprint or "").encode("utf-8")
        ).hexdigest(),
        "threshold_lattice": {
            "s": lattice_summary(s_priors, s_means),
            "r": lattice_summary(r_priors, r_means),
            "monotonic_draws": monotonic_draws,
            "monotonicity_pass": monotonic_draws == simulation_count,
            "shared_percentile_per_draw": True,
        },
        "directionality": {
            "initiator": {
                key: {
                    "count": count,
                    "model_frequency": count / simulation_count,
                    "posterior_mean": initiator_weights[key],
                }
                for key, count in initiator_counts.items()
            },
            "driver": {
                key: {
                    "count": count,
                    "model_frequency": count / simulation_count,
                    "posterior_mean": driver_weights[key],
                }
                for key, count in driver_counts.items()
            },
            "sampled_separately": True,
        },
        "primary_initiator_mechanics": {
            "initiator": primary_initiator,
            "draws": primary_initiator_draws,
            "metrics": {
                key: {
                    "count": count,
                    "conditional_model_frequency": (
                        count / primary_initiator_draws
                        if primary_initiator_draws
                        else 0.0
                    ),
                    "posterior_mean": mechanic_means[key],
                }
                for key, count in mechanic_counts.items()
            },
        },
        "rung_achievement": {
            "s": _distribution_table(s_exact, "S", simulation_count),
            "r": _distribution_table(r_exact, "R", simulation_count),
            "historical_frontiers": historical_frontiers or {},
            "current_frontiers": current_frontiers or {},
        },
        "gate_state": gate_state or {},
        "assertions": {
            "simulation_frequency_is_behavior_probability": False,
            "simulation_frequency_is_consent_probability": False,
            "simulation_frequency_is_hidden_desire_probability": False,
            "source_evidence_mutated": False,
            "gate_state_mutated": False,
            "formal_wall_mutated": False,
            "historical_frontier_mutated": False,
            "current_frontier_mutated": False,
            "gate_evidence_overrides_model": True,
            "consent_frontier_independent": True,
            "observable_selectable_selected_enacted_distinct": True,
            "action_frontier_equals_consent_frontier": False,
        },
        "interpretation": (
            "Frequencies quantify robustness/uncertainty under the configured "
            "model only; they are not forecasts of another person's choices."
        ),
    }
