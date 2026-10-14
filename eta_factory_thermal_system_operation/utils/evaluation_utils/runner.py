"""Evaluate explicitly constructed ETA Ctrl experiments and save local results."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Protocol

from eta_ctrl.core import EtaCtrl
from eta_ctrl.util.utils import deep_mapping_update

from eta_factory_thermal_system_operation.utils.evaluation_utils.results import (
    EvaluationResult,
    aggregate_metrics,
    read_episodes,
)
from eta_factory_thermal_system_operation.utils.evaluation_utils.scenarios import EvaluationScenario


@dataclass(frozen=True)
class EvaluationOutput:
    """Optional episode outputs. Metrics are always saved during evaluation.

    ``plots`` enables PNG/PDF rendering at ETA Ctrl's plot interval.
    ``episode_csv`` saves the full state log of every completed episode.
    Neither option affects KPI or reward calculation.
    """

    plots: bool = False
    episode_csv: bool = True


class EvaluationCallback(Protocol):
    """Receive a complete, already saved result. The caller owns the callback."""

    def on_evaluation_end(self, result: EvaluationResult) -> None:
        """Process results after all episodes and local report saving finish."""
        ...


@dataclass
class EvaluationRunner:
    """Prepare scenario overrides, run an experiment, and collect all episodes.

    Pass ``config_overwrite()`` to the ordinary EtaCtrl constructor, then pass
    that instance to ``evaluate()``. With no scenario, existing experiment
    settings are retained. Callbacks run after saving; their failures propagate
    while leaving the local report available for retrying an upload.
    """

    scenario: EvaluationScenario | None = None
    output: EvaluationOutput = field(default_factory=EvaluationOutput)
    invalid_metric_values: Mapping[str, tuple[float, ...]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.scenario is not None and self.scenario.mode != "simulation":
            raise ValueError("The evaluation runner requires a simulation scenario; use a confirmed live entry point.")

    def config_overwrite(self, overrides: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Return ETA Ctrl overrides; explicit overrides take precedence over the scenario.

        Recording and output options are owned by this runner. No controller
        constructor arguments or W&B settings are forwarded through this API.
        """
        base = self.scenario.config_overwrite() if self.scenario is not None else {}
        config = deep_mapping_update(base, overrides or {})
        if self.scenario is not None:
            config["settings"] = replace(self.scenario, settings=config["settings"]).config_overwrite()["settings"]
        settings = config.setdefault("settings", {})
        settings.setdefault("environment", {}).update(
            save_evaluation_summary=True, render_plots=self.output.plots, save_episode_csv=self.output.episode_csv
        )
        if settings.get("n_environments", 1) > 1:
            config.setdefault("setup", {}).setdefault(
                "vectorizer_import", "stable_baselines3.common.vec_env.subproc_vec_env.SubprocVecEnv"
            )
        return config

    def evaluate(
        self,
        experiment: EtaCtrl,
        *,
        series_name: str,
        run_name: str,
        callbacks: Sequence[EvaluationCallback] = (),
    ) -> EvaluationResult:
        """Call play(), save every episode and its aggregate, then notify callbacks.

        ETA Ctrl may finish up to ``n_environments - 1`` extra episodes in its
        last vector step. All completed episodes are retained and counted.
        """
        config = experiment.config
        settings = config.settings
        environment = settings.environment
        if not environment.get("save_evaluation_summary", False):
            raise ValueError("Construct the experiment with evaluation.config_overwrite() to record episode results.")
        requested, workers = settings.n_episodes_play, settings.n_environments
        if not isinstance(requested, int) or requested < 1 or workers < 1:
            raise ValueError("Evaluation requires positive episode and environment counts.")
        directory = config.results_path / series_name
        report_path = directory / f"{run_name}_evaluation.json"
        if report_path.exists() or any(directory.glob(f"{run_name}_*_episode_result.json")):
            raise FileExistsError(f"Results already exist for {series_name}/{run_name}; choose a new run name.")
        effective_settings = settings.model_dump(exclude={"environment": {"scenario_manager", "state_config"}})
        experiment.play(series_name=series_name, run_name=run_name)
        if settings.n_environments != workers:
            raise RuntimeError("ETA Ctrl changed the requested environment count; check the controller/vectorizer.")
        episodes = read_episodes(experiment.run_info.series_results_path, run_name)
        if not requested <= len(episodes) < requested + workers:
            raise RuntimeError(f"Expected {requested} to {requested + workers - 1} episodes, got {len(episodes)}.")
        result = EvaluationResult(
            scenario=self.scenario.name if self.scenario else None,
            seed=settings.seed,
            episodes_requested=requested,
            settings=effective_settings,
            episodes=episodes,
            summary=aggregate_metrics(episodes, self.invalid_metric_values),
            report_path=report_path,
        )
        result.save()
        for callback in callbacks:
            callback.on_evaluation_end(result)
        return result
