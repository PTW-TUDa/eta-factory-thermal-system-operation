from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from eta_factory_thermal_system_operation.agents.offline_rl.common.dataset import (
    OfflineDataset,
    dataset_sha256,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import IQL_ROOT
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    DRLAgentDiscreteActionMap,
)

logger = logging.getLogger(__name__)
# Experiment settings: edit these values before running this module.
DATASET_PATH = IQL_ROOT / "data_sources" / "real_world" / "data" / "04_eneffco_dataset.npz"
OUTPUT_DIRECTORY = IQL_ROOT / "data_sources" / "real_world" / "reports" / "04_eneffco_dataset_analysis"


def summarize_dataset(dataset: OfflineDataset, *, path: Path) -> dict[str, Any]:
    """Calculate reproducible scalar diagnostics for one canonical dataset.

    The summary records provenance, terminal counts, action support and entropy,
    episode lengths/returns, reward statistics, and one distribution summary per
    named observation feature.
    """

    action_values, action_counts = np.unique(dataset.actions, return_counts=True)
    action_probabilities = action_counts / action_counts.sum()
    episode_lengths = np.bincount(dataset.episode_id)
    episode_returns = np.bincount(dataset.episode_id, weights=dataset.rewards)
    return {
        "path": str(path),
        "sha256": dataset_sha256(path),
        "metadata": dataset.metadata,
        "transitions": dataset.n_transitions,
        "episodes": int(dataset.episode_ids.size),
        "terminated": int(dataset.terminated.sum()),
        "truncated": int(dataset.truncated.sum()),
        "observation_dim": dataset.observation_dim,
        "actions_present": int(action_values.size),
        "actions_missing": sorted(set(range(81)) - set(action_values.tolist())),
        "action_entropy": float(-(action_probabilities * np.log(action_probabilities)).sum()),
        "action_counts": {str(action): int(count) for action, count in zip(action_values, action_counts, strict=True)},
        "episode_length": _statistics(episode_lengths),
        "episode_return": _statistics(episode_returns),
        "reward": _statistics(dataset.rewards),
        "observations": {
            name: _statistics(dataset.observations[:, index]) for index, name in enumerate(dataset.observation_names)
        },
    }


def analyze_dataset(dataset_path: Path, output_dir: Path) -> dict[str, Any]:
    """Validate a dataset and write its JSON summary plus distribution PDFs.

    Args:
        dataset_path: Canonical offline NPZ file to inspect.
        output_dir: Destination for ``summary.json`` and three PDF reports.

    Returns:
        The same summary mapping written to ``summary.json``.
    """

    dataset = OfflineDataset.load(dataset_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = summarize_dataset(dataset, path=dataset_path)
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    _plot_actions(dataset, output_dir / "action_distributions.pdf")
    _plot_observations(dataset, output_dir / "observation_distributions.pdf")
    _plot_episodes(dataset, output_dir / "episode_distributions.pdf")
    logger.info(
        "Analyzed %s transitions, %s episodes, and %s/81 actions. Output: %s",
        dataset.n_transitions,
        dataset.episode_ids.size,
        summary["actions_present"],
        output_dir,
    )
    return summary


def _statistics(values: np.ndarray) -> dict[str, float | int]:
    """Return count, minimum, mean, median, maximum, and population deviation.

    Args:
        values: Values flattened into a one-dimensional sample.

    Raises:
        ValueError: If any sample is NaN or infinite.
    """

    values = np.asarray(values, dtype=np.float64).reshape(-1)
    finite = values[np.isfinite(values)]
    if finite.size != values.size:
        raise ValueError("Dataset analysis encountered NaN or infinity.")
    return {
        "count": int(finite.size),
        "min": float(finite.min()),
        "mean": float(finite.mean()),
        "median": float(np.median(finite)),
        "max": float(finite.max()),
        "std": float(finite.std()),
    }


def _plot_actions(dataset: OfflineDataset, path: Path) -> None:
    """Plot joint action IDs and decoded CHP/boiler/VSI component frequencies."""

    component_actions = np.stack(
        [DRLAgentDiscreteActionMap.decode_action(action) for action in dataset.actions],
        axis=0,
    )
    with PdfPages(path) as pdf:
        figure, axis = plt.subplots(figsize=(18, 6))
        values, counts = np.unique(dataset.actions, return_counts=True)
        bars = axis.bar(values, counts, width=0.8, align="center")
        axis.bar_label(bars, labels=[str(count) for count in counts], padding=2, fontsize=5, rotation=90)
        axis.set_xticks(range(81))
        axis.set(title="Joint Discrete(81) action distribution", xlabel="Action ID", ylabel="Transitions")
        axis.margins(y=0.15)
        axis.grid(axis="y", alpha=0.2)
        figure.tight_layout()
        pdf.savefig(figure)
        plt.close(figure)

        figure, axes = plt.subplots(2, 2, figsize=(12, 8))
        names = ("CHP1", "CHP2", "boiler", "VSI")
        for index, axis in enumerate(axes.flat):
            values, counts = np.unique(component_actions[:, index], return_counts=True)
            bars = axis.bar(values, counts, width=0.8, align="center")
            axis.bar_label(bars, labels=[str(count) for count in counts], padding=2, fontsize=8)
            axis.set(title=names[index], xlabel="Component action", ylabel="Transitions", xticks=[0, 1, 2])
            axis.margins(y=0.12)
        figure.tight_layout()
        pdf.savefig(figure)
        plt.close(figure)


def _plot_observations(dataset: OfflineDataset, path: Path) -> None:
    """Plot the current-observation distribution for every named feature."""

    plots_per_page = 6
    with PdfPages(path) as pdf:
        for start in range(0, dataset.observation_dim, plots_per_page):
            figure, axes = plt.subplots(3, 2, figsize=(12, 12))
            names = dataset.observation_names[start : start + plots_per_page]
            for offset, (axis, name) in enumerate(zip(axes.flat, names, strict=False)):
                axis.hist(
                    dataset.observations[:, start + offset],
                    bins=50,
                )
                axis.set_title(name, fontsize=9)
                axis.grid(alpha=0.2)
            for axis in axes.flat[len(names) :]:
                axis.set_visible(False)
            figure.tight_layout()
            pdf.savefig(figure)
            plt.close(figure)


def _plot_episodes(dataset: OfflineDataset, path: Path) -> None:
    """Plot empirical episode-length and undiscounted-return distributions."""

    lengths = np.bincount(dataset.episode_id)
    returns = np.bincount(dataset.episode_id, weights=dataset.rewards)
    with PdfPages(path) as pdf:
        figure, axes = plt.subplots(1, 2, figsize=(12, 5))
        axes[0].hist(lengths, bins=min(30, lengths.size))
        axes[0].set(title="Episode lengths", xlabel="Transitions", ylabel="Episodes")
        axes[1].hist(returns, bins=min(30, returns.size))
        axes[1].set(title="Episode returns", xlabel="Return", ylabel="Episodes")
        figure.tight_layout()
        pdf.savefig(figure)
        plt.close(figure)


def main() -> None:
    """Analyze the dataset selected in the experiment settings."""

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    dataset_path = DATASET_PATH.resolve()
    output_dir = (
        OUTPUT_DIRECTORY.resolve()
        if OUTPUT_DIRECTORY is not None
        else dataset_path.parent / f"{dataset_path.stem}_analysis"
    )
    analyze_dataset(dataset_path, output_dir)


if __name__ == "__main__":
    main()
