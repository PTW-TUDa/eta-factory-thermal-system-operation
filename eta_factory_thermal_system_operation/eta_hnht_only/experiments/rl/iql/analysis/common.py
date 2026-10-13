"""Helpers shared by the IQL evaluation studies in this folder."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.iql_checkpoint import PRIMARY_METRICS
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EvaluationResult

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SECONDS_PER_DAY = 86400
SERIES_NAME = "evaluation"
SCENARIO_NAME = "randomized_7_day"
# Arrows define the preferred direction and therefore the ranking order.
# reward_total is the sum of reward-calculation cost terms, so lower is better.
METRIC_LABELS = {
    "reward_total": "Total episode costs (reward_total) ↓",
    "reward_per_day": "Costs per simulated day (reward_total) ↓",
    "wear_and_tear/chp_mean_runtime": "CHP mean runtime [h] ↑",
    "security_of_supply/rmse": "Supply temperature RMSE [K] ↓",
    "security_of_supply/exceeded_temperature_limits_abs": "Temperature limit exceedances [h] ↓",
    "energy_efficiency/overall_energy_efficiency": "Overall energy efficiency [%] ↑",
    "costs/costs_of_thermal_energy": "Cost of thermal energy [€/kWh] ↓",
    "CO2_emissions/CO2_of_thermal_energy": "CO₂ of thermal energy [kg/kWh] ↓",
}
MARKERS = ("o", "s", "^")

__all__ = ["plt"]


def lower_is_better(metric: str) -> bool:
    """Return the ranking direction encoded in :data:`METRIC_LABELS`."""
    return "↓" in METRIC_LABELS[metric]


def as_values(values: int | Sequence[int]) -> tuple[int, ...]:
    """Accept scalar study settings, including parenthesized integers like (32)."""
    return (values,) if isinstance(values, int) else tuple(values)


def run_name(days: int, episodes: int, seed: int, policy: str) -> str:
    return f"{policy}_{days}d_{episodes}episodes_seed{seed}"


def study_settings(days: int, episodes: int, seed: int, n_environments: int) -> dict[str, int]:
    """Return the scenario settings a study overrides; all others come from the scenario."""
    return {
        "episode_duration": days * SECONDS_PER_DAY,
        "n_episodes_play": episodes,
        "n_environments": n_environments,
        "seed": seed,
    }


def load_or_evaluate(
    report: Path,
    settings: Mapping[str, Any],
    evaluate: Callable[[], EvaluationResult] | None,
) -> EvaluationResult:
    """Reuse a completed report or run ``evaluate``, then check that settings match.

    Pass ``evaluate=None`` to require an existing report, for example when
    only regenerating plots.
    """
    if report.exists():
        result = EvaluationResult.load(report)
    elif evaluate is None:
        raise FileNotFoundError(f"Missing evaluation report: {report}")
    else:
        result = evaluate()
    if (
        any(result.settings.get(key) != value for key, value in settings.items())
        or len(result.episodes) != settings["n_episodes_play"]
    ):
        raise ValueError(f"Report does not match the requested evaluation: {report}. Use a fresh output directory.")
    return result


def metric_rows(result: EvaluationResult, *, days: int, episodes: int, seed: int, policy: str) -> list[dict]:
    """Retain excluded KPI counts and normalize reward using actual episode time."""
    actual_days = np.array(
        [
            episode.context["episode_steps"] * result.settings["sampling_time"] / SECONDS_PER_DAY
            for episode in result.episodes
        ]
    )
    rewards = np.array([episode.numeric_metrics.get("reward_total", np.nan) for episode in result.episodes])
    normalized = rewards / np.where(actual_days > 0, actual_days, np.nan)
    valid = normalized[np.isfinite(normalized)]
    base = {
        "days": days,
        "episodes": episodes,
        "seed": seed,
        "policy": policy,
        "episodes_completed": len(result.episodes),
        "early_termination_fraction": float(np.mean(actual_days < days)),
        "mean_simulated_days": float(np.mean(actual_days)),
        "report_path": str(result.report_path),
    }
    rows = []
    for metric in ("reward_total", *PRIMARY_METRICS):
        summary = result.summary.get(metric)
        rows.append(
            {
                **base,
                "metric": metric,
                "mean": summary.mean if summary else None,
                "episode_std": summary.std if summary else None,
                "episode_sample_std": (
                    summary.std * np.sqrt(summary.count / (summary.count - 1))
                    if summary and summary.std is not None and summary.count > 1
                    else None
                ),
                "valid_episodes": summary.count if summary else 0,
                "excluded_episodes": len(result.episodes) - (summary.count if summary else 0),
            }
        )
    rows.append(
        {
            **base,
            "metric": "reward_per_day",
            "mean": float(valid.mean()) if valid.size else None,
            "episode_std": float(valid.std()) if valid.size else None,
            "episode_sample_std": float(valid.std(ddof=1)) if valid.size > 1 else None,
            "valid_episodes": int(valid.size),
            "excluded_episodes": len(result.episodes) - int(valid.size),
        }
    )
    return rows
