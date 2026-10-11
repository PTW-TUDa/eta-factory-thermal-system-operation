"""One-off evaluation sensitivity study, with local reports and plots (no W&B).

Run from the repository root:
    poetry run python -m `
        eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.analysis.evaluate_scenario_sensitivity

The default study runs 36 evaluations: 7/14 days x 16/32/64 episodes x
seeds 123/124/125 x automatic/IQL. Edit the constants below for a smaller run.
Durations, episode counts and seeds accept a single integer or a tuple/list;
for example, EPISODE_COUNTS = 32 or EPISODE_COUNTS = (16, 32, 64).
The randomized_7_day scenario supplies all other settings, including parameter
and storage randomization. No scenario definitions or controller configs change.

Completed reports are reused on rerun. Use a fresh output directory if changing
the checkpoint or other experiment settings. Interrupted runs must also use a
fresh directory (the runner refuses to overwrite partial episode results). Use
--plot-only to regenerate CSVs and PNG/PDF plots from the saved reports.
Error bars are sample standard deviations of seed means, not confidence
intervals. Within-seed episode spread is saved separately in seed_metrics.csv.
Environment count stays fixed; changing it can change random sample sequences.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from itertools import product
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from eta_ctrl import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.iql_checkpoint import PRIMARY_METRICS
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EvaluationResult
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput
from eta_factory_thermal_system_operation.utils.rl_utils.iql.eta_ctrl_adapter import IQLEtaCtrl

matplotlib.use("Agg")
import matplotlib.pyplot as plt

CHECKPOINT_PATH = HNHT_ROOT / "results/iql_sweeps/iql_sweep_v2/012/training/step_150000.pt"
OUTPUT_DIRECTORY = HNHT_ROOT / "results/iql_scenario_sensitivity"
EPISODE_DAYS = (7, 14)
EPISODE_COUNTS = (16, 32, 64)
SEEDS = (123, 124, 125)
N_ENVIRONMENTS = 16
POLICIES = ("automatic", "iql")
SECONDS_PER_DAY = 86400
SERIES_NAME = "evaluation"
METRIC_LABELS = {
    "reward_total": "Total episode reward ↑",
    "reward_per_day": "Reward per simulated day ↑",
    "wear_and_tear/chp_mean_runtime": "CHP mean runtime [h] ↑",
    "security_of_supply/rmse": "Supply temperature RMSE [K] ↓",
    "security_of_supply/exceeded_temperature_limits_abs": "Temperature limit exceedances [h] ↓",
    "energy_efficiency/overall_energy_efficiency": "Overall energy efficiency [%] ↑",
    "costs/costs_of_thermal_energy": "Cost of thermal energy [€/kWh] ↓",
    "CO2_emissions/CO2_of_thermal_energy": "CO₂ of thermal energy [kg/kWh] ↓",
}
COLORS = {"automatic": "#d97706", "iql": "#2563eb"}
MARKERS = ("o", "s", "^")
logger = logging.getLogger(__name__)


def as_values(values: int | Sequence[int]) -> tuple[int, ...]:
    """Accept scalar study settings, including parenthesized integers like (32)."""
    return (values,) if isinstance(values, int) else tuple(values)


def run_name(days: int, episodes: int, seed: int, policy: str) -> str:
    return f"{policy}_{days}d_{episodes}episodes_seed{seed}"


def evaluate_configuration(
    directory: Path, checkpoint: Path, days: int, episodes: int, seed: int, policy: str
) -> EvaluationResult:
    """Construct either controller explicitly, overriding only study settings."""
    evaluation = HNHTEvaluationRunner("randomized_7_day", output=EvaluationOutput(plots=False, episode_csv=False))
    overrides = evaluation.config_overwrite(
        {
            "paths": {"results_relpath": str(directory)},
            "settings": {
                "episode_duration": days * SECONDS_PER_DAY,
                "n_episodes_play": episodes,
                "n_environments": N_ENVIRONMENTS,
                "seed": seed,
            },
        }
    )
    if policy == "iql":
        experiment = IQLEtaCtrl(
            root_path=HNHT_ROOT,
            config_name="config",
            config_relpath="experiments/rl/iql",
            checkpoint_path=checkpoint,
            config_overwrite=overrides,
        )
    else:
        experiment = EtaCtrl(
            root_path=HNHT_ROOT,
            config_name="config",
            config_relpath="experiments/automatic",
            config_overwrite=overrides,
        )
    return evaluation.evaluate(experiment, series_name=SERIES_NAME, run_name=run_name(days, episodes, seed, policy))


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
            "valid_episodes": int(valid.size),
            "excluded_episodes": len(result.episodes) - int(valid.size),
        }
    )
    return rows


def plot_metric(ax: plt.Axes, frame: pd.DataFrame, metric: str, days: int | None = None) -> None:
    """Show seed points plus equally weighted seed means and sample std."""
    selected = frame.loc[frame["metric"] == metric]
    if days is not None:
        selected = selected.loc[selected["days"] == days]
    groups = list(product(as_values(EPISODE_DAYS) if days is None else (days,), as_values(EPISODE_COUNTS)))
    for policy in POLICIES:
        offset = -0.14 if policy == "automatic" else 0.14
        means, deviations = [], []
        for index, (duration, count) in enumerate(groups):
            values = selected.loc[
                (selected["policy"] == policy) & (selected["days"] == duration) & (selected["episodes"] == count)
            ]
            means.append(values["mean"].mean())
            deviations.append(values["mean"].std(ddof=1))
            for seed_index, seed in enumerate(as_values(SEEDS)):
                point = values.loc[values["seed"] == seed, "mean"]
                ax.scatter(
                    np.full(len(point), index + offset + (seed_index - 1) * 0.035),
                    point,
                    color=COLORS[policy],
                    marker=MARKERS[seed_index % len(MARKERS)],
                    s=27,
                    alpha=0.6,
                    zorder=3,
                )
        ax.errorbar(
            np.arange(len(groups)) + offset,
            means,
            yerr=deviations,
            color=COLORS[policy],
            fmt="D",
            markersize=5,
            capsize=4,
            linewidth=1.5,
            label=policy.upper() if policy == "iql" else "Automatic",
            zorder=4,
        )
    ax.set_xticks(range(len(groups)), [f"{duration}d / {count}" for duration, count in groups])
    ax.set_xlabel("Episode duration / episode count")
    ax.set_title(METRIC_LABELS[metric], fontsize=11, loc="left")
    ax.grid(axis="y", alpha=0.2)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", labelsize=8)
    ax.ticklabel_format(axis="y", style="sci", scilimits=(-3, 4), useOffset=False)
    if selected["mean"].notna().sum() == 0:
        ax.text(0.5, 0.5, "No valid episode values", ha="center", va="center", transform=ax.transAxes, color="0.4")


def save_analysis(frame: pd.DataFrame, directory: Path) -> None:
    """Save seed-level and across-seed statistics, then two publication-size plots."""
    frame.to_csv(directory / "seed_metrics.csv", index=False)
    summary = frame.groupby(["days", "episodes", "policy", "metric"], sort=False)["mean"].agg(
        mean="mean", seed_std="std", valid_seeds="count"
    )
    summary.to_csv(directory / "configuration_summary.csv")
    runs = frame.drop_duplicates(["days", "episodes", "policy", "seed"])
    runs[
        [
            "days",
            "episodes",
            "policy",
            "seed",
            "episodes_completed",
            "early_termination_fraction",
            "mean_simulated_days",
            "report_path",
        ]
    ].to_csv(directory / "run_diagnostics.csv", index=False)
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 10}):
        durations = as_values(EPISODE_DAYS)
        fig, axes = plt.subplots(
            2, len(durations), figsize=(6 * len(durations), 8), layout="constrained", squeeze=False
        )
        for column, days in enumerate(durations):
            for row, metric in enumerate(("reward_total", "reward_per_day")):
                plot_metric(axes[row, column], frame, metric, days)
        axes[0, 0].legend(frameon=False)
        fig.suptitle("Evaluation sensitivity: automatic control and IQL", fontsize=17)
        fig.supxlabel("Diamonds: mean ± sample SD across seeds. Small points: seeds 123 ○, 124 □, 125 △.", fontsize=10)
        for suffix in ("png", "pdf"):
            fig.savefig(directory / f"reward_sensitivity.{suffix}", dpi=200)
        plt.close(fig)

        fig, axes = plt.subplots(2, 4, figsize=(20, 9), layout="constrained")
        for ax, metric in zip(axes.flat, METRIC_LABELS, strict=True):
            plot_metric(ax, frame, metric)
        axes[0, 0].legend(frameon=False)
        fig.suptitle("Primary evaluation metrics across durations, episode counts and seeds", fontsize=17)
        fig.supxlabel("Diamonds: mean ± sample SD across seeds. Small points: seeds 123 ○, 124 □, 125 △.", fontsize=10)
        for suffix in ("png", "pdf"):
            fig.savefig(directory / f"primary_metrics_sensitivity.{suffix}", dpi=200)
        plt.close(fig)
    logger.info("Analysis saved to %s", directory)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plot-only", action="store_true", help="Require saved reports; do not run simulations.")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIRECTORY)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    directory = args.output_dir.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    if N_ENVIRONMENTS < 1 or any(count % N_ENVIRONMENTS for count in as_values(EPISODE_COUNTS)):
        raise ValueError("N_ENVIRONMENTS must be positive and divide each episode count to avoid extra episodes.")
    checkpoint = CHECKPOINT_PATH.resolve(strict=not args.plot_only)
    rows = []
    configurations = list(product(as_values(EPISODE_DAYS), as_values(EPISODE_COUNTS), as_values(SEEDS), POLICIES))
    for index, (days, episodes, seed, policy) in enumerate(configurations, start=1):
        name = run_name(days, episodes, seed, policy)
        report = directory / SERIES_NAME / f"{name}_evaluation.json"
        logger.info("[%s/%s] %s", index, len(configurations), name)
        if report.exists():
            result = EvaluationResult.load(report)
        elif args.plot_only:
            raise FileNotFoundError(f"Missing evaluation report: {report}")
        else:
            result = evaluate_configuration(directory, checkpoint, days, episodes, seed, policy)
        expected_settings = {
            "episode_duration": days * SECONDS_PER_DAY,
            "n_episodes_play": episodes,
            "n_environments": N_ENVIRONMENTS,
            "seed": seed,
        }
        if any(result.settings.get(key) != value for key, value in expected_settings.items()):
            raise ValueError(f"Report settings do not match this study: {report}. Use a fresh output directory.")
        if len(result.episodes) != episodes:
            raise ValueError(f"Expected exactly {episodes} completed episodes in {report}.")
        rows.extend(metric_rows(result, days=days, episodes=episodes, seed=seed, policy=policy))
        # Save intermediate statistics so long studies retain useful partial output.
        pd.DataFrame(rows).to_csv(directory / "seed_metrics.csv", index=False)
    save_analysis(pd.DataFrame(rows), directory)


if __name__ == "__main__":
    main()
