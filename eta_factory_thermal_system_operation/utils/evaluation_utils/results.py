"""Durable episode results and aggregation, independent of plotting and tracking."""

from __future__ import annotations

import json
import math
import numbers
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from statistics import mean, pstdev
from typing import Any


def metrics_with_nulls(data: Mapping[str, Any]) -> dict[str, Any]:
    """Copy nested metrics, replacing nonfinite numbers with JSON-compatible nulls."""
    result = {}
    for key, value in data.items():
        if isinstance(value, Mapping):
            result[key] = metrics_with_nulls(value)
        elif isinstance(value, numbers.Number) and not math.isfinite(value):
            result[key] = None
        else:
            result[key] = value
    return result


def _flatten_metric_values(data: Mapping[str, Any], prefix: str = "") -> dict[str, float | None]:
    """Retain unavailable leaves so aggregation can count exclusions, including all-null metrics."""
    result = {}
    for key, value in data.items():
        name = f"{prefix}/{key}" if prefix else key
        if isinstance(value, Mapping):
            if "value" in value:
                result.update(_flatten_metric_values({name: value["value"]}))
            else:
                result.update(_flatten_metric_values(value, name))
        elif value is None:
            result[name] = None
        elif isinstance(value, numbers.Number) and not isinstance(value, bool):
            result[name] = float(value) if math.isfinite(value) else None
    return result


def flatten_metrics(data: Mapping[str, Any], prefix: str = "") -> dict[str, float]:
    """Extract finite numeric KPIs, including nested ``value``/``unit`` records."""
    return {name: value for name, value in _flatten_metric_values(data, prefix).items() if value is not None}


@dataclass(frozen=True)
class EpisodeResult:
    """One episode's KPIs (including units), reward terms and sampled initial state.

    In worker files, ``episode`` is the worker-local index used by ETA Ctrl.
    Collection assigns a global index starting at one for the aggregate report.
    """

    episode: int
    environment: int
    context: dict[str, Any]
    metrics: dict[str, Any]

    @property
    def numeric_metrics(self) -> dict[str, float]:
        return flatten_metrics(self.metrics)

    def save(self, path: Path) -> None:
        """Write once; never replace an earlier episode's result."""
        payload = asdict(self)
        payload["metrics"] = metrics_with_nulls(self.metrics)
        with path.open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, allow_nan=False)


@dataclass(frozen=True)
class MetricSummary:
    """Population mean/std and counts after excluding unavailable values."""

    mean: float | None
    std: float | None
    count: int
    excluded: int


def aggregate_metrics(
    episodes: list[EpisodeResult], invalid_values: Mapping[str, tuple[float, ...]]
) -> dict[str, MetricSummary]:
    """Exclude unavailable values and declared sentinels; negative rewards remain valid."""
    grouped: dict[str, list[float | None]] = {}
    for episode in episodes:
        for name, value in _flatten_metric_values(episode.metrics).items():
            grouped.setdefault(name, []).append(value)
    result = {}
    for name, values in grouped.items():
        valid = [value for value in values if value is not None and value not in invalid_values.get(name, ())]
        result[name] = MetricSummary(
            mean(valid) if valid else None, pstdev(valid) if valid else None, len(valid), len(values) - len(valid)
        )
    return result


def read_episodes(directory: Path, run_name: str) -> list[EpisodeResult]:
    """Collect all worker files, ordered by completion step and worker ID."""
    pattern = re.compile(rf"{re.escape(run_name)}_\d+-\d+_episode_result\.json")
    episodes = [
        EpisodeResult(**json.loads(path.read_text(encoding="utf-8")))
        for path in directory.glob("*_episode_result.json")
        if pattern.fullmatch(path.name)
    ]
    episodes.sort(key=lambda item: (item.context["completion_step"], item.environment, item.episode))
    return [replace(episode, episode=index) for index, episode in enumerate(episodes, start=1)]


@dataclass(frozen=True)
class EvaluationResult:
    """Complete local evaluation, reusable for analysis or a later tracking upload."""

    scenario: str | None
    seed: int | None
    episodes_requested: int
    settings: dict[str, Any]
    episodes: list[EpisodeResult]
    summary: dict[str, MetricSummary]
    report_path: Path

    def save(self) -> None:
        """Save the complete result before invoking external callbacks."""
        payload = asdict(self)
        payload.pop("report_path")
        for episode in payload["episodes"]:
            episode["metrics"] = metrics_with_nulls(episode["metrics"])
        with self.report_path.open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, allow_nan=False, default=str)

    @classmethod
    def load(cls, path: Path) -> EvaluationResult:
        """Load a saved report without running a simulator."""
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["episodes"] = [EpisodeResult(**episode) for episode in payload["episodes"]]
        payload["summary"] = {name: MetricSummary(**value) for name, value in payload["summary"].items()}
        return cls(**payload, report_path=path)
