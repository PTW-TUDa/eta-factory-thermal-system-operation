"""Checkpoint identity and ranking checks for the standalone comparison study."""

from pathlib import Path

import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.analysis import evaluate_checkpoints as study
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EpisodeResult, EvaluationResult


def test_discovery_orders_stored_steps_and_retains_final_model(monkeypatch, tmp_path: Path) -> None:
    steps = {"step_2.pt": 2, "step_10.pt": 10, "model.pt": 10}
    for name in steps:
        (tmp_path / name).touch()
    monkeypatch.setattr(study, "load_checkpoint", lambda path: {"step": steps[path.name]})
    checkpoints = study.discover_checkpoints(tmp_path)
    assert [(step, path.name) for step, path in checkpoints] == [(2, "step_2.pt"), (10, "model.pt"), (10, "step_10.pt")]
    with pytest.raises(FileNotFoundError, match=r"No \.pt checkpoints"):
        study.discover_checkpoints(tmp_path / "missing")


def test_resume_rejects_changed_checkpoint_or_seed_pool(monkeypatch, tmp_path: Path) -> None:
    checkpoint = tmp_path / "model.pt"
    checkpoint.write_bytes(b"original")
    output = tmp_path / "results"
    directory = study.prepare_checkpoint_directory(output, checkpoint, 10)
    assert study.prepare_checkpoint_directory(output, checkpoint, 10) == directory
    monkeypatch.setattr(study, "SEEDS", (123, 4123, 8123))
    with pytest.raises(ValueError, match="Checkpoint/settings changed"):
        study.prepare_checkpoint_directory(output, checkpoint, 10)


def test_rankings_respect_metric_direction_and_measure_agreement(tmp_path: Path) -> None:
    rows = [
        {
            "checkpoint": f"step_{step}.pt",
            "step": step,
            "days": days,
            "episodes": 16,
            "metric": metric,
            "mean": float(step if days == 7 else 40 - step),
            "seed": seed,
        }
        for step in (10, 20, 30)
        for days in (7, 14)
        for metric in ("reward_per_day", "costs/costs_of_thermal_energy")
        for seed in (123, 1123, 2123)
    ]
    study.save_rankings(pd.DataFrame(rows), tmp_path)
    summary = pd.read_csv(tmp_path / "checkpoint_summary.csv")
    seven_day = summary.loc[(summary["days"] == 7) & (summary["step"] == 30)].set_index("metric")
    # reward_per_day is a cost (lower is better), like costs_of_thermal_energy.
    assert seven_day.loc["reward_per_day", "rank"] == 3
    assert seven_day.loc["costs/costs_of_thermal_energy", "rank"] == 3
    runtime_rows = [{**row, "metric": "wear_and_tear/chp_mean_runtime"} for row in rows]
    (tmp_path / "runtime").mkdir()
    study.save_rankings(pd.DataFrame(runtime_rows), tmp_path / "runtime")
    runtime = pd.read_csv(tmp_path / "runtime" / "checkpoint_summary.csv")
    assert runtime.loc[(runtime["days"] == 7) & (runtime["step"] == 30), "rank"].tolist() == [1]
    agreement = pd.read_csv(tmp_path / "ranking_agreement.csv").dropna(subset=["spearman_rank_correlation"])
    assert len(agreement) == 2
    assert agreement["spearman_rank_correlation"].tolist() == pytest.approx([-1, -1])


def test_completed_report_is_reused_without_loading_model(monkeypatch, tmp_path: Path) -> None:
    settings = {"episode_duration": 14 * 86400, "n_episodes_play": 16, "n_environments": 16, "seed": 1123}
    directory = tmp_path / "evaluation"
    directory.mkdir()
    report = directory / "iql_14d_16episodes_seed1123_evaluation.json"
    result = EvaluationResult(
        "randomized_7_day",
        1123,
        16,
        settings,
        [EpisodeResult(index, 1, {}, {}) for index in range(16)],
        {},
        report,
    )
    result.save()

    def unexpected_model_load(**kwargs) -> None:
        pytest.fail("Completed evaluation should not construct/load a model")

    monkeypatch.setattr(study, "IQLEtaCtrl", unexpected_model_load)
    assert study.evaluate_checkpoint(tmp_path, tmp_path / "missing.pt", 14, 16, 1123) == result
