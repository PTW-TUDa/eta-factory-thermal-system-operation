from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from stable_baselines3.common.buffers import ReplayBuffer
from stable_baselines3.common.save_util import load_from_pkl

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.trajectory_recorder import OBSERVATION_PREFIX

logger = logging.getLogger(__name__)

DEFAULT_DATASET_PATH = HNHT_ROOT / "results" / "qrdqn_automatic_dataset"
MAX_PLOT_SAMPLES = 200_000
PLOTS_PER_PAGE = 6


@dataclass
class Dataset:
    """Arrays required for a compact trajectory or replay-buffer inspection."""

    observations: dict[str, np.ndarray]
    actions: np.ndarray
    rewards: np.ndarray
    terminated: np.ndarray
    truncated: np.ndarray
    source: str
    metadata: dict[str, Any]

    @property
    def n_transitions(self) -> int:
        return int(self.rewards.size)


def load_npz_dataset(paths: list[Path]) -> Dataset:
    """Load and concatenate the unmodified contents of trajectory NPZ files."""
    observation_batches: dict[str, list[np.ndarray]] = {}
    actions: list[np.ndarray] = []
    rewards: list[np.ndarray] = []
    terminated: list[np.ndarray] = []
    truncated: list[np.ndarray] = []
    file_metadata: list[dict[str, Any]] = []
    expected_keys: set[str] | None = None

    for path in paths:
        with np.load(path, allow_pickle=False) as data:
            metadata = json.loads(str(data["metadata"].item()))
            observation_keys = set(metadata["observation_keys"])
            if expected_keys is None:
                expected_keys = observation_keys
                observation_batches = {key: [] for key in observation_keys}
            elif observation_keys != expected_keys:
                raise ValueError(f"Observation keys differ in trajectory file {path}.")

            file_metadata.append(metadata)
            for key in observation_keys:
                observation_batches[key].append(data[f"{OBSERVATION_PREFIX}{key}"])
            actions.append(data["actions"])
            rewards.append(data["rewards"])
            terminated.append(data["terminated"])
            truncated.append(data["truncated"])

    return Dataset(
        observations={key: np.concatenate(values) for key, values in observation_batches.items()},
        actions=np.concatenate(actions),
        rewards=np.concatenate(rewards),
        terminated=np.concatenate(terminated),
        truncated=np.concatenate(truncated),
        source="trajectory_npz",
        metadata={
            "files": len(paths),
            "action_maps": sorted({str(metadata.get("action_map")) for metadata in file_metadata}),
            "format_versions": sorted(
                {metadata.get("format_version") for metadata in file_metadata},
                key=str,
            ),
        },
    )


def load_replay_buffer(path: Path) -> Dataset:
    """Load the populated part of an SB3 replay-buffer pickle."""
    replay_buffer = load_from_pkl(path)
    if not isinstance(replay_buffer, ReplayBuffer):
        raise TypeError(f"{path} does not contain an SB3 ReplayBuffer: {type(replay_buffer).__name__}")

    positions = replay_buffer.size()
    n_transitions = positions * replay_buffer.n_envs
    if isinstance(replay_buffer.observations, dict):
        observations = {
            key: values[:positions].reshape((n_transitions, *values.shape[2:]))
            for key, values in replay_buffer.observations.items()
        }
    else:
        values = replay_buffer.observations
        observations = {"observation": values[:positions].reshape((n_transitions, *values.shape[2:]))}

    timeouts = getattr(replay_buffer, "timeouts", np.zeros_like(replay_buffer.dones))[:positions].reshape(-1)
    dones = replay_buffer.dones[:positions].reshape(-1).astype(bool)
    truncated = timeouts.astype(bool)

    return Dataset(
        observations=observations,
        actions=replay_buffer.actions[:positions].reshape((n_transitions, replay_buffer.action_dim)),
        rewards=replay_buffer.rewards[:positions].reshape(-1),
        terminated=np.logical_and(dones, np.logical_not(truncated)),
        truncated=truncated,
        source="sb3_replay_buffer",
        metadata={
            "buffer_size": replay_buffer.buffer_size * replay_buffer.n_envs,
            "full": replay_buffer.full,
            "n_environments": replay_buffer.n_envs,
            "positions_used": positions,
        },
    )


def numeric_summary(values: np.ndarray) -> dict[str, float | int | list[int]]:
    """Return shape, validity counts, and descriptive statistics."""
    flat = np.asarray(values, dtype=np.float64).reshape(-1)
    finite = flat[np.isfinite(flat)]
    summary: dict[str, float | int | list[int]] = {
        "shape": list(values.shape),
        "values": int(flat.size),
        "finite": int(finite.size),
        "nan_or_inf": int(flat.size - finite.size),
    }
    if finite.size:
        summary.update(
            {
                "min": float(np.min(finite)),
                "p05": float(np.percentile(finite, 5)),
                "mean": float(np.mean(finite)),
                "median": float(np.median(finite)),
                "p95": float(np.percentile(finite, 95)),
                "max": float(np.max(finite)),
                "std": float(np.std(finite)),
            }
        )
    return summary


def summarize_dataset(dataset: Dataset) -> dict[str, Any]:
    """Build a JSON-serializable dataset report."""
    flattened_actions = dataset.actions.reshape(dataset.n_transitions, -1)
    summary: dict[str, Any] = {
        "source": dataset.source,
        "transitions": dataset.n_transitions,
        "metadata": dataset.metadata,
        "terminal_transitions": int(np.count_nonzero(dataset.terminated)),
        "truncated_transitions": int(np.count_nonzero(dataset.truncated)),
        "rewards": numeric_summary(dataset.rewards),
        "actions": {
            "shape": list(dataset.actions.shape),
            "dimensions": [numeric_summary(flattened_actions[:, index]) for index in range(flattened_actions.shape[1])],
        },
        "observations": {key: numeric_summary(values) for key, values in sorted(dataset.observations.items())},
    }

    if flattened_actions.shape[1] == 1 and np.all(np.isfinite(flattened_actions)):
        action_values = flattened_actions[:, 0]
        if np.allclose(action_values, np.rint(action_values)):
            unique, counts = np.unique(action_values.astype(np.int64), return_counts=True)
            summary["actions"]["counts"] = {
                str(action): int(count) for action, count in zip(unique, counts, strict=True)
            }
    return summary


def plot_actions(dataset: Dataset, output_path: Path) -> None:
    """Plot a discrete action count or continuous action histograms."""
    actions = dataset.actions.reshape(dataset.n_transitions, -1)
    if actions.shape[1] == 0:
        figure, axis = plt.subplots(figsize=(10, 4))
        axis.text(0.5, 0.5, "No agent actions were recorded.", ha="center", va="center")
        axis.set_axis_off()
        figure.tight_layout()
        figure.savefig(output_path, dpi=180)
        plt.close(figure)
        return

    unique_actions_per_dimension = [np.unique(values[np.isfinite(values)]).size for values in actions.T]
    figure_width = max(12, min(32, max(unique_actions_per_dimension, default=1) * 0.4))
    figure, axes = plt.subplots(
        actions.shape[1],
        1,
        figsize=(figure_width, max(4, 3 * actions.shape[1])),
        squeeze=False,
    )
    for index, axis in enumerate(axes[:, 0]):
        values = actions[:, index]
        finite = values[np.isfinite(values)]
        if finite.size and np.allclose(finite, np.rint(finite)) and np.unique(finite).size <= 100:
            unique, counts = np.unique(finite.astype(np.int64), return_counts=True)
            bars = axis.bar(unique, counts)
            axis.bar_label(
                bars,
                labels=[f"{count:,}" for count in counts],
                padding=2,
                fontsize=6,
                rotation=90,
            )
            axis.set_xticks(unique, labels=[str(action) for action in unique], fontsize=7, rotation=90)
            axis.margins(y=0.2)
            axis.set_ylabel("Transitions")
        else:
            axis.hist(_plot_sample(finite), bins=50)
            axis.set_ylabel("Frequency")
        axis.set_title(f"Action dimension {index}")
        axis.set_xlabel("Action")
        axis.grid(alpha=0.2)
    figure.tight_layout()
    figure.savefig(output_path, dpi=180)
    plt.close(figure)


def plot_observations(dataset: Dataset, output_path: Path) -> None:
    """Write observation histograms to a multi-page PDF."""
    observations = sorted(dataset.observations.items())
    with PdfPages(output_path) as pdf:
        for page_start in range(0, len(observations), PLOTS_PER_PAGE):
            figure, axes = plt.subplots(3, 2, figsize=(12, 12))
            page_observations = observations[page_start : page_start + PLOTS_PER_PAGE]
            for axis, (name, values) in zip(axes.flat, page_observations, strict=False):
                finite = np.asarray(values, dtype=np.float64).reshape(-1)
                finite = finite[np.isfinite(finite)]
                axis.hist(_plot_sample(finite), bins=50)
                axis.set_title(name, fontsize=9)
                axis.set_ylabel("Frequency")
                axis.grid(alpha=0.2)
            for axis in axes.flat[len(page_observations) :]:
                axis.set_visible(False)
            figure.tight_layout()
            pdf.savefig(figure)
            plt.close(figure)


def _plot_sample(values: np.ndarray) -> np.ndarray:
    """Deterministically limit plot input without changing summary statistics."""
    if values.size <= MAX_PLOT_SAMPLES:
        return values
    stride = int(np.ceil(values.size / MAX_PLOT_SAMPLES))
    return values[::stride]


def resolve_datasets(path: Path) -> list[tuple[Dataset, Path]]:
    """Resolve every supported dataset at a path and assign separate output directories."""
    if path.is_dir():
        datasets: list[tuple[Dataset, Path]] = []
        trajectory_files = sorted(path.glob("*trajectory.npz"))
        if trajectory_files:
            datasets.append((load_npz_dataset(trajectory_files), path / "trajectory_analysis"))
        replay_buffers = sorted(path.glob("*.pkl"))
        datasets.extend(
            (load_replay_buffer(replay_buffer), path / f"{replay_buffer.stem}_analysis")
            for replay_buffer in replay_buffers
        )
        if not datasets:
            raise FileNotFoundError(f"No trajectory NPZ files or replay-buffer PKLs found in {path}.")
        return datasets
    if path.suffix.lower() == ".npz":
        return [(load_npz_dataset([path]), path.parent / f"{path.stem}_analysis")]
    if path.suffix.lower() == ".pkl":
        return [(load_replay_buffer(path), path.parent / f"{path.stem}_analysis")]
    raise ValueError(f"Expected an NPZ file, PKL file, or dataset directory, got: {path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect QR-DQN trajectory NPZ files or an SB3 replay buffer.")
    parser.add_argument("path", nargs="?", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--output-dir", type=Path, help="Defaults to an analysis directory beside the input.")
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args()
    datasets = resolve_datasets(args.path.resolve())
    requested_output_dir = args.output_dir.resolve() if args.output_dir is not None else None

    for dataset, default_output_dir in datasets:
        output_dir = default_output_dir
        if requested_output_dir is not None:
            output_dir = requested_output_dir / default_output_dir.name if len(datasets) > 1 else requested_output_dir
        inspect_dataset(dataset, output_dir)


def inspect_dataset(dataset: Dataset, output_dir: Path) -> None:
    """Write the summary and, for replay buffers, distribution plots."""
    output_dir.mkdir(parents=True, exist_ok=True)

    summary = summarize_dataset(dataset)
    summary_path = output_dir / "summary.json"
    with summary_path.open("w", encoding="utf-8") as file:
        json.dump(summary, file, indent=2, sort_keys=True)

    if dataset.source == "sb3_replay_buffer":
        plot_actions(dataset, output_dir / "action_distribution.pdf")
        plot_observations(dataset, output_dir / "observation_distributions.pdf")

    logger.info("Source: %s", dataset.source)
    logger.info("Transitions: %s", dataset.n_transitions)
    logger.info("Actions: %s", dataset.actions.shape)
    if "counts" in summary["actions"]:
        logger.info("Action counts: %s", summary["actions"]["counts"])
    logger.info("Observations (%s): %s", len(dataset.observations), ", ".join(sorted(dataset.observations)))
    if dataset.source == "trajectory_npz":
        logger.info("NPZ contents are reported without conversion; plots are generated only for replay-buffer PKLs.")
    logger.info("Analysis written to %s", output_dir)


if __name__ == "__main__":
    main()
