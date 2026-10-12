"""Compare evaluation configurations across every IQL checkpoint in a folder.

Run from the repository root:
    poetry run python -m `
        eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.analysis.evaluate_checkpoints

Edit CHECKPOINT_DIRECTORY and CONFIGURATIONS below, or pass --checkpoint-dir.
Defaults: 7/14 days x 16 episodes, using the sensitivity study's spaced seeds.
All .pt files directly inside the folder are evaluated, including model.pt.
Their stored training steps determine ordering; duplicate steps remain separate
checkpoints. Each seed is reused across checkpoints and configurations.

Results are saved locally, without W&B or episode time-series exports. Completed
reports are reused; metadata guards against changed checkpoints/settings. If a
run is interrupted mid-evaluation, choose a fresh --output-dir for that study.
--plot-only regenerates analysis from seed_metrics.csv without loading models
or running simulations, and also works with partially completed studies.

Lines show each seed's episode mean. Bands show sample SD across valid episodes,
not uncertainty in the mean. Ranking CSVs compare equally weighted seed means;
reward_per_day is more comparable between durations than total episode reward.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.agents.offline_rl.iql.checkpoint import load_checkpoint
from eta_factory_thermal_system_operation.agents.offline_rl.iql.eta_ctrl_adapter import IQLEtaCtrl
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.analysis import (
    evaluate_scenario_sensitivity as sensitivity,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EvaluationResult
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput

plt = sensitivity.plt
CHECKPOINT_DIRECTORY = HNHT_ROOT / "results/iql_sweeps/iql_sweep_v2/012/training"
OUTPUT_DIRECTORY = HNHT_ROOT / "results/iql_checkpoint_comparison"
CONFIGURATIONS = ((7, 16), (14, 16))
SEEDS = sensitivity.SEEDS
N_ENVIRONMENTS = 16
logger = logging.getLogger(__name__)


def discover_checkpoints(directory: Path) -> list[tuple[int, Path]]:
    """Read stored steps rather than assuming all filenames contain a step."""
    checkpoints = []
    for path in directory.glob("*.pt"):
        step = load_checkpoint(path)["step"]
        if not isinstance(step, int) or step < 0:
            raise ValueError(f"Invalid training step in {path}: {step!r}")
        checkpoints.append((step, path.resolve()))
    if not checkpoints:
        raise FileNotFoundError(f"No .pt checkpoints found in {directory}")
    return sorted(checkpoints, key=lambda item: (item[0], item[1].name))


def prepare_checkpoint_directory(output: Path, checkpoint: Path, step: int) -> Path:
    """Persist identity/settings and refuse reuse when inputs have changed."""
    directory = output / checkpoint.stem
    directory.mkdir(parents=True, exist_ok=True)
    stat = checkpoint.stat()
    metadata = {
        "checkpoint": str(checkpoint),
        "step": step,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "configurations": [list(config) for config in CONFIGURATIONS],
        "seeds": list(sensitivity.as_values(SEEDS)),
        "n_environments": N_ENVIRONMENTS,
        "scenario": json.loads((HNHT_ROOT / "evaluation/scenarios/randomized_7_day.json").read_text()),
        "controller_config": json.loads((HNHT_ROOT / "experiments/rl/iql/config.json").read_text()),
    }
    path = directory / "checkpoint_metadata.json"
    if path.exists():
        if json.loads(path.read_text()) != metadata:
            raise ValueError(f"Checkpoint/settings changed for {checkpoint.name}; choose a fresh output directory.")
    else:
        path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return directory


def evaluate_checkpoint(directory: Path, checkpoint: Path, days: int, episodes: int, seed: int) -> EvaluationResult:
    """Apply the existing sweep scenario, overriding only study settings."""
    name = sensitivity.run_name(days, episodes, seed, "iql")
    report = directory / sensitivity.SERIES_NAME / f"{name}_evaluation.json"
    settings = {
        "episode_duration": days * sensitivity.SECONDS_PER_DAY,
        "n_episodes_play": episodes,
        "n_environments": N_ENVIRONMENTS,
        "seed": seed,
    }
    if report.exists():
        result = EvaluationResult.load(report)
    else:
        evaluation = HNHTEvaluationRunner("randomized_7_day", output=EvaluationOutput(plots=False, episode_csv=False))
        experiment = IQLEtaCtrl(
            root_path=HNHT_ROOT,
            config_name="config",
            config_relpath="experiments/rl/iql",
            checkpoint_path=checkpoint,
            config_overwrite=evaluation.config_overwrite(
                {
                    "paths": {"results_relpath": str(directory)},
                    "settings": settings,
                }
            ),
        )
        result = evaluation.evaluate(experiment, series_name=sensitivity.SERIES_NAME, run_name=name)
    if any(result.settings.get(key) != value for key, value in settings.items()) or len(result.episodes) != episodes:
        raise ValueError(f"Report does not match the requested evaluation: {report}")
    return result


def save_rankings(frame: pd.DataFrame, output: Path) -> None:
    """Report checkpoint ordering and agreement between evaluation configurations."""
    summary = (
        frame.groupby(["checkpoint", "step", "days", "episodes", "metric"], sort=False)["mean"]
        .agg(
            mean="mean",
            seed_std="std",
            valid_seeds="count",
        )
        .reset_index()
    )
    # Arrows in the existing metric labels define the preferred direction.
    summary["rank"] = summary.groupby(["days", "episodes", "metric"])["mean"].transform(
        lambda values: values.rank(ascending="↓" in sensitivity.METRIC_LABELS[summary.loc[values.index[0], "metric"]])
    )
    summary.to_csv(output / "checkpoint_summary.csv", index=False)
    agreement = []
    configurations = frame[["days", "episodes"]].drop_duplicates().itertuples(index=False, name=None)
    configurations = list(configurations)
    for metric in sensitivity.METRIC_LABELS:
        ranks = summary.loc[summary["metric"] == metric]
        for index, left in enumerate(configurations):
            for right in configurations[index + 1 :]:
                a = ranks.loc[(ranks["days"] == left[0]) & (ranks["episodes"] == left[1])].set_index("checkpoint")
                b = ranks.loc[(ranks["days"] == right[0]) & (ranks["episodes"] == right[1])].set_index("checkpoint")
                paired = pd.concat([a["rank"].rename("left"), b["rank"].rename("right")], axis=1).dropna()
                correlation = (
                    paired["left"].corr(paired["right"])
                    if (
                        len(paired) > 1
                        and paired["left"].min() != paired["left"].max()
                        and paired["right"].min() != paired["right"].max()
                    )
                    else np.nan
                )
                agreement.append(
                    {
                        "metric": metric,
                        "left_config": f"{left[0]}d_{left[1]}episodes",
                        "right_config": f"{right[0]}d_{right[1]}episodes",
                        "common_checkpoints": len(paired),
                        "spearman_rank_correlation": correlation,
                    }
                )
    pd.DataFrame(agreement).to_csv(output / "ranking_agreement.csv", index=False)


def plot_checkpoints(frame: pd.DataFrame, output: Path) -> None:
    """Use configuration columns and KPI rows; show seed means over checkpoints."""
    checkpoints = frame[["checkpoint", "step"]].drop_duplicates().sort_values(["step", "checkpoint"])
    names = checkpoints["checkpoint"].tolist()
    labels = [f"{row.step / 1000:g}k\n{Path(row.checkpoint).stem}" for row in checkpoints.itertuples(index=False)]
    configs = list(
        frame[["days", "episodes"]]
        .drop_duplicates()
        .sort_values(["days", "episodes"])
        .itertuples(index=False, name=None)
    )
    seeds = sorted(frame["seed"].unique())
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 10}):
        fig, axes = plt.subplots(
            len(sensitivity.METRIC_LABELS),
            len(configs),
            figsize=(max(8, 7 * len(configs)), 20),
            sharey="row",
            squeeze=False,
        )
        for column, (days, episodes) in enumerate(configs):
            for row, metric in enumerate(sensitivity.METRIC_LABELS):
                ax = axes[row, column]
                selected = frame.loc[
                    (frame["days"] == days) & (frame["episodes"] == episodes) & (frame["metric"] == metric)
                ]
                colors = plt.get_cmap("Blues")(np.linspace(0.55, 0.85, len(seeds)))
                for seed_index, seed in enumerate(seeds):
                    values = selected.loc[selected["seed"] == seed].set_index("checkpoint").reindex(names)
                    means = values["mean"].to_numpy(dtype=float)
                    spread = values["episode_sample_std"].to_numpy(dtype=float)
                    ax.plot(
                        range(len(names)),
                        means,
                        color=colors[seed_index],
                        marker=sensitivity.MARKERS[seed_index % len(sensitivity.MARKERS)],
                        linewidth=1.5,
                        markersize=4,
                        label=f"Seed {seed}",
                    )
                    ax.fill_between(
                        range(len(names)), means - spread, means + spread, color=colors[seed_index], alpha=0.08
                    )
                title = sensitivity.METRIC_LABELS[metric]
                ax.set_title(
                    f"{days} days x {episodes} episodes\n{title}" if row == 0 else title, loc="left", fontsize=11
                )
                ax.grid(axis="y", alpha=0.2)
                ax.spines[["top", "right"]].set_visible(False)
                ax.set_xticks(range(len(names)), labels if row == len(sensitivity.METRIC_LABELS) - 1 else [])
                ax.tick_params(axis="x", labelsize=7, labelrotation=45)
                ax.ticklabel_format(axis="y", style="sci", scilimits=(-3, 4), useOffset=False)
                if row == len(sensitivity.METRIC_LABELS) - 1:
                    ax.set_xlabel("Checkpoint (training step / filename)")
        fig.suptitle("IQL checkpoint comparison", fontsize=17)
        handles, legend_labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(
            handles, legend_labels, loc="lower center", bbox_to_anchor=(0.5, 0.032), ncol=len(seeds), frameon=False
        )
        fig.text(
            0.5,
            0.014,
            "Lines: episode mean per seed. Shaded bands: ± sample SD across episodes.",
            ha="center",
            fontsize=10,
        )
        fig.tight_layout(rect=(0, 0.085, 1, 0.975), h_pad=1.2)
        for suffix in ("png", "pdf"):
            fig.savefig(output / f"checkpoint_comparison.{suffix}", dpi=200)
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--checkpoint-dir", type=Path, default=CHECKPOINT_DIRECTORY)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIRECTORY)
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / "seed_metrics.csv"
    if args.plot_only:
        frame = pd.read_csv(csv_path)
    else:
        if N_ENVIRONMENTS < 1 or any(episodes < 1 or episodes % N_ENVIRONMENTS for _, episodes in CONFIGURATIONS):
            raise ValueError("Environment count must be positive and divide each episode count.")
        checkpoints = discover_checkpoints(args.checkpoint_dir.resolve())
        rows = []
        for index, (step, checkpoint) in enumerate(checkpoints, start=1):
            directory = prepare_checkpoint_directory(output, checkpoint, step)
            for days, episodes in CONFIGURATIONS:
                for seed in sensitivity.as_values(SEEDS):
                    logger.info(
                        "Checkpoint %s/%s: %s, %sd x %s episodes, seed %s",
                        index,
                        len(checkpoints),
                        checkpoint.name,
                        days,
                        episodes,
                        seed,
                    )
                    result = evaluate_checkpoint(directory, checkpoint, days, episodes, seed)
                    rows.extend(
                        {**row, "checkpoint": checkpoint.name, "checkpoint_path": str(checkpoint), "step": step}
                        for row in sensitivity.metric_rows(
                            result, days=days, episodes=episodes, seed=seed, policy="iql"
                        )
                    )
                    pd.DataFrame(rows).to_csv(csv_path, index=False)
        frame = pd.DataFrame(rows)
    save_rankings(frame, output)
    plot_checkpoints(frame, output)
    logger.info("Checkpoint comparison saved to %s", output)


if __name__ == "__main__":
    main()
