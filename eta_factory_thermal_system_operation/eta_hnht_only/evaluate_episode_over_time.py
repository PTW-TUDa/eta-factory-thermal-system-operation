import json
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from hnht_utils.evaluation import EpisodeEvaluator


def _flatten_eval_dict(d: dict) -> dict:
    flat = {}
    for block_name, block in d.items():
        if not isinstance(block, dict):
            continue
        for metric_name, metric in block.items():
            if isinstance(metric, dict) and "value" in metric:
                unit = metric.get("unit", "")
                key = f"{block_name}.{metric_name}"
                if unit:
                    key = f"{key}[{unit}]"
                flat[key] = metric["value"]
            else:
                flat[f"{block_name}.{metric_name}"] = metric
    return flat


def evaluate_episode_over_time(
    episode_df: pd.DataFrame,
    config: dict,
    *,
    every_n_steps: int = 1,
    min_steps: int = 1,
) -> pd.DataFrame:
    sampling_time = float(config["settings"]["sampling_time"])
    rows = []
    n = len(episode_df)

    for end in range(min_steps, n + 1, every_n_steps):
        sub_df = episode_df.iloc[:end].copy()
        evaluator = EpisodeEvaluator(
            path_results=None,
            episode_df=sub_df,
            sampling_time=sampling_time,
            episode_duration=end * sampling_time,
        )
        eval_dict = evaluator.evaluate_hnht_only_episode(save_name=None)
        flat = _flatten_eval_dict(eval_dict)
        flat["n_steps"] = end
        rows.append(flat)

    return pd.DataFrame(rows).set_index("n_steps").sort_index()


def find_converged_step(
    mean: pd.Series,
    std: pd.Series,
    threshold_cv: float = 0.05,
) -> int | None:
    """
    Find the first step at which a metric has converged across scenarios.

    Convergence is defined as the coefficient of variation (CV = std / |mean|)
    dropping below `threshold_cv` and staying there for the remainder of the series.
    The CV measures relative cross-scenario spread, making it comparable across
    metrics with different units and scales.

    Args:
        mean: Mean of the metric across scenarios at each step.
        std: Standard deviation of the metric across scenarios at each step.
        threshold_cv: Maximum allowed CV to consider the metric converged (default: 0.05 = 5%).

    Returns:
        The step index at which the metric converges, or None if it never converges.
    """

    cv = std / mean.abs()

    for i in range(len(cv)):
        if (cv.iloc[i:] < threshold_cv).all():
            return mean.index[i]
    return None


if __name__ == "__main__":

    @dataclass
    class MetricConfig:
        label: str
        ymin: float | None = None
        ymax: float | None = None

    base_dir = Path("eta_factory_thermal_system_operation/eta_hnht_only/results/automatic_mode_live_scenario_over_time")
    fig_name = "results_LiveScenario.png"

    episode_files = sorted(base_dir.glob("*_episode.csv"))  # find all episode csv files in the directory

    # only use first episode file for sampling time, assuming all episodes have the same config
    info_file = base_dir / "experiment_1_info.json"
    with info_file.open() as f:
        config = json.load(f)

    all_scenario_metrics: list[pd.DataFrame] = []
    for episode_file in episode_files:
        episode_df = pd.read_csv(episode_file, sep=";", decimal=",", index_col=0)
        metrics_df = evaluate_episode_over_time(episode_df=episode_df, config=config, every_n_steps=10)
        all_scenario_metrics.append(metrics_df)

    # the shape is (n_scenarios, n_steps, n_cols)
    stacked_array = np.stack([df.to_numpy() for df in all_scenario_metrics], axis=0)
    metric_columns = all_scenario_metrics[0].columns
    common_index = all_scenario_metrics[0].index

    mean_df = pd.DataFrame(stacked_array.mean(axis=0), index=common_index, columns=metric_columns)
    std_df = pd.DataFrame(stacked_array.std(axis=0), index=common_index, columns=metric_columns)
    min_df = pd.DataFrame(stacked_array.min(axis=0), index=common_index, columns=metric_columns)
    max_df = pd.DataFrame(stacked_array.max(axis=0), index=common_index, columns=metric_columns)

    # calculate coefficient of variation
    cv_df = std_df / mean_df.abs()

    columns_to_plot = {
        "energy_efficiency.overall_energy_efficiency[%]": MetricConfig("Energy Efficiency in %"),
        "security_of_supply.rmse[Kelvin]": MetricConfig("RMSE in Kelvin"),
        "wear_and_tear.chp_mean_runtime[hours]": MetricConfig("CHP Mean Runtime in hours"),
        "costs.costs_of_thermal_energy[Euro/kWh]": MetricConfig("Costs in Euro/kWh", ymin=0, ymax=0.3),
    }

    fig, axes = plt.subplots(len(columns_to_plot), 1, figsize=(14, 18), sharex=True)

    for ax, (col, cfg) in zip(axes, columns_to_plot.items(), strict=True):
        mean = mean_df[col]
        std = std_df[col]
        cv = cv_df[col]
        x = mean.index

        # Min/max band across scenarios
        ax.fill_between(x, min_df[col], max_df[col], alpha=0.15, color="steelblue", label="Min/Max")
        # ±1 std band across scenarios
        ax.fill_between(x, mean - std, mean + std, alpha=0.35, color="steelblue", label="±1 Standard Deviation")
        # Mean line
        ax.plot(x, mean, color="steelblue", linewidth=1.5, label="Mean")

        # Final ±1 std as reference lines
        ax.axhline(mean.iloc[-1] - std.iloc[-1], color="gray", linestyle="--", linewidth=0.8, alpha=0.7)
        ax.axhline(mean.iloc[-1] + std.iloc[-1], color="gray", linestyle="--", linewidth=0.8, alpha=0.7)

        # Convergence marker
        converged_step = find_converged_step(mean, std, threshold_cv=0.1)
        if converged_step is not None:
            ax.axvline(
                converged_step,
                color="tomato",
                linestyle="--",
                linewidth=1.5,
                label=f"Converged at step {converged_step}",
            )

        # CV on secondary axis
        ax_cv = ax.twinx()
        ax_cv.plot(x, cv, color="darkorange", linewidth=1.0, linestyle=":", label="CV")
        ax_cv.set_ylabel("CV", color="darkorange", fontsize=7)
        ax_cv.tick_params(axis="y", labelcolor="darkorange", labelsize=7)
        ax_cv.set_ylim(0, 1)

        # Combine legends from both axes
        handles, labels = ax.get_legend_handles_labels()
        handles_cv, labels_cv = ax_cv.get_legend_handles_labels()
        ax.legend(handles + handles_cv, labels + labels_cv, fontsize=7, loc="upper right")

        ax.set_ylabel(cfg.label)
        ax.set_ylim(cfg.ymin, cfg.ymax)
        ax.grid(True, alpha=0.3)

    axes[-1].set_xlabel("Number of Steps")
    fig.suptitle("Episode Metrics Over Time — All Scenarios")
    plt.tight_layout()
    plt.savefig(base_dir / fig_name, dpi=300, bbox_inches="tight")
    plt.close()
