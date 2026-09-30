"""Optional W&B reporting for completed evaluations."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import wandb

from eta_factory_thermal_system_operation.paths import WANDB_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EvaluationResult


class WandbEvaluationCallback:
    """Upload episode histories, a table and aggregates after local evaluation.

    Pass ``project`` to create and finish a run for this evaluation, or pass an
    existing training/sweep ``run`` to report into it without finishing it.
    A saved report loaded through ``EvaluationResult.load`` can also be uploaded.
    """

    def __init__(
        self,
        run: Any | None = None,
        *,
        project: str | None = None,
        entity: str | None = None,
        series_name: str = "evaluation",
        run_name: str = "experiment_1",
        tags: list[str] | None = None,
    ) -> None:
        if run is None and not project:
            raise ValueError("Provide a W&B run or a project for a new evaluation run.")
        if run is not None and project is not None:
            raise ValueError("Provide either an existing W&B run or a project, not both.")
        self.run = run
        self.project = project
        self.entity = entity
        self.series_name = series_name
        self.run_name = run_name
        self.tags = tags

    def on_evaluation_end(self, result: EvaluationResult) -> None:
        """Upload all episodes and population mean/std/count for each metric."""
        owns_run = self.run is None
        if owns_run:
            WANDB_ROOT.mkdir(parents=True, exist_ok=True)
            self.run = wandb.init(
                project=self.project,
                entity=self.entity,
                name=f"{self.series_name}/{self.run_name}",
                dir=str(WANDB_ROOT),
                save_code=True,
                reinit="finish_previous",
                tags=self.tags,
            )
        try:
            self._upload(result)
        finally:
            if owns_run and self.run is not None:
                try:
                    self.run.finish()
                finally:
                    self.run = None

    def _upload(self, result: EvaluationResult) -> None:
        """Report an evaluation to the active run."""
        self.run.config.update(
            {
                "evaluation_scenario": result.scenario,
                "evaluation_seed": result.seed,
                "evaluation_settings": json.loads(json.dumps(result.settings, default=str)),
            },
            allow_val_change=True,
        )
        self.run.define_metric("eval/episode")
        self.run.define_metric("eval/episode_metric/*", step_metric="eval/episode")
        rows = []
        for episode in result.episodes:
            metrics = episode.numeric_metrics
            self.run.log(
                {"eval/episode": episode.episode, **{f"eval/episode_metric/{k}": v for k, v in metrics.items()}}
            )
            rows.append(
                {
                    "episode": episode.episode,
                    "environment": episode.environment,
                    **{
                        key: json.dumps(value) if isinstance(value, (dict, list)) else value
                        for key, value in episode.context.items()
                    },
                    **metrics,
                }
            )
        summary = {
            "eval/episodes_requested": result.episodes_requested,
            "eval/episodes_completed": len(result.episodes),
        }
        for name, metric in result.summary.items():
            summary[f"eval/n/{name}"] = metric.count
            summary[f"eval/n_excluded/{name}"] = metric.excluded
            if metric.mean is not None:
                summary[f"eval/mean/{name}"] = metric.mean
                summary[f"eval/std/{name}"] = metric.std
                # Retain existing sweep objective names, now representing the mean.
                summary[f"eval/{name}"] = metric.mean
        self.run.log({"eval/episodes": wandb.Table(dataframe=pd.DataFrame(rows)), **summary})
        self.run.summary.update(summary)
