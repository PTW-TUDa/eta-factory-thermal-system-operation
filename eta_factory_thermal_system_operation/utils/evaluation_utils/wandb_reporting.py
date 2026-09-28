"""Optional evaluation callback for a W&B run owned by the caller."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pandas as pd
import wandb

from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EvaluationResult


@dataclass
class WandbEvaluationCallback:
    """Upload episode histories, a table and aggregates after local evaluation.

    Supply a run created with ``wandb.init`` or the existing training/sweep run.
    This callback never creates or finishes a run and has no project defaults.
    It can also upload a report loaded through ``EvaluationResult.load``.
    """

    run: Any

    def on_evaluation_end(self, result: EvaluationResult) -> None:
        """Upload all episodes and population mean/std/count for each metric."""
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
