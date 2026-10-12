from __future__ import annotations

import math
from pathlib import Path
from types import SimpleNamespace

from eta_factory_thermal_system_operation.agents.offline_rl.iql import sweep_runner
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation import iql_checkpoint
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import sweep


def test_iql_checkpoint_metrics_use_requested_categories() -> None:
    metrics = iql_checkpoint.categorize_iql_metrics(
        {
            "reward_total": 10.0,
            "reward_gas_costs": 2.0,
            "wear_and_tear/chp_mean_runtime": 3.0,
            "security_of_supply/rmse": 4.0,
            "security_of_supply/exceeded_temperature_limits_abs": 5.0,
            "energy_efficiency/overall_energy_efficiency": 6.0,
            "costs/costs_of_thermal_energy": 7.0,
            "CO2_emissions/CO2_of_thermal_energy": 8.0,
            "costs/costs_total": 9.0,
            "energy_efficiency/thermal_energy_efficiency": None,
        }
    )

    assert math.isnan(metrics.pop("eval_secondary/energy_efficiency/thermal_energy_efficiency"))
    assert metrics == {
        "eval_primary/reward_total": 10.0,
        "eval_reward/reward_total": 10.0,
        "eval_reward/reward_gas_costs": 2.0,
        "eval_primary/chp_mean_runtime": 3.0,
        "eval_primary/rmse": 4.0,
        "eval_primary/exceeded_temperature_limits_abs": 5.0,
        "eval_primary/overall_energy_efficiency": 6.0,
        "eval_primary/costs_of_thermal_energy": 7.0,
        "eval_primary/CO2_of_thermal_energy": 8.0,
        "eval_secondary/costs/costs_total": 9.0,
    }


def test_sweep_runner_evaluates_four_checkpoints_on_one_run(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        sweep_runner,
        "load_config",
        lambda path: {"settings": {"agent": {"n_steps": 200_000, "log_interval": 100}}},
    )
    evaluated: list[tuple[Path, int]] = []

    class _Trainer:
        def save(self, path: Path) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"checkpoint")

    def fake_train_iql(**kwargs) -> None:
        assert kwargs["n_steps"] == 200_000
        assert kwargs["evaluation_interval"] == 50_000
        trainer = _Trainer()
        for step in (50_000, 100_000, 150_000, 200_000):
            kwargs["on_evaluation"](trainer, step)

    def evaluate_checkpoint(checkpoint: Path, trial_results: Path, step: int) -> dict[str, float]:
        assert checkpoint.is_file()
        assert checkpoint.parent == trial_results / "training"
        evaluated.append((checkpoint, step))
        return {"eval_primary/reward_total": float(len(evaluated))}

    monkeypatch.setattr(sweep_runner, "train_iql", fake_train_iql)
    runner = sweep_runner.IQLSweepRunner(
        dataset_path=tmp_path / "dataset.npz",
        training_config_path=tmp_path / "config.json",
        sweep_config_path=tmp_path / "sweep.yaml",
        results_root=tmp_path / "results",
        sweep_name="test_sweep",
        project="test",
        entity=None,
        wandb_directory=tmp_path,
        evaluate_checkpoint=evaluate_checkpoint,
        evaluation_interval=50_000,
    )
    logged: list[tuple[int, dict]] = []
    callback = SimpleNamespace(
        run_name="test_sweep/000",
        on_evaluation_end=lambda metrics, *, step: logged.append((step, dict(metrics))),
        finish=lambda error: None,
    )

    runner._run_trial(callback)

    assert [path.name for path, _ in evaluated] == [
        f"step_{step:06d}.pt" for step in (50_000, 100_000, 150_000, 200_000)
    ]
    assert [step for step, _ in logged] == [50_000, 100_000, 150_000, 200_000]
    assert logged[-1][1] == {"eval_primary/reward_total": 4.0}


def test_hnht_sweep_evaluator_uses_randomized_scenario(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sweep, "HNHT_ROOT", tmp_path)
    observed: dict = {}

    def fake_evaluate(checkpoint: Path, **kwargs) -> dict[str, float]:
        observed.update(checkpoint=checkpoint, **kwargs)
        return {"eval_primary/reward_total": 42.0}

    monkeypatch.setattr(sweep, "evaluate_iql_checkpoint", fake_evaluate)
    checkpoint = tmp_path / "results" / "training" / "step_050000.pt"

    metrics = sweep.evaluate_sweep_checkpoint(checkpoint, tmp_path / "results", 50_000)

    assert metrics == {"eval_primary/reward_total": 42.0}
    assert observed["scenario_name"] == "randomized_7_day"
    assert observed["results_relpath"] == "results"
    assert observed["run_name"] == "step_050000"
    assert observed["output"].plots is False
    assert observed["output"].episode_csv is False


def test_hnht_checkpoint_helper_saves_evaluation(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(iql_checkpoint, "HNHT_ROOT", tmp_path)
    observed: dict = {}

    class _Evaluation:
        def __init__(self, scenario: str, *, output) -> None:
            observed["scenario"] = scenario
            observed["output"] = output

        def config_overwrite(self, overrides: dict) -> dict:
            return overrides

        def evaluate(self, experiment, *, series_name: str, run_name: str):
            observed.update(experiment=experiment, series_name=series_name, run_name=run_name)
            return SimpleNamespace(summary={"reward_total": SimpleNamespace(mean=42.0)})

    monkeypatch.setattr(iql_checkpoint, "HNHTEvaluationRunner", _Evaluation)
    monkeypatch.setattr(iql_checkpoint, "IQLEtaCtrl", lambda **kwargs: kwargs)
    checkpoint = tmp_path / "results" / "training" / "step_050000.pt"
    metrics = iql_checkpoint.evaluate_iql_checkpoint(
        checkpoint,
        scenario_name="randomized_7_day",
        results_relpath="results",
        run_name="step_050000",
        output=sweep.EvaluationOutput(plots=False, episode_csv=False),
    )

    assert metrics == {
        "eval_primary/reward_total": 42.0,
        "eval_reward/reward_total": 42.0,
    }
    assert observed["scenario"] == "randomized_7_day"
    assert observed["output"].plots is False
    assert observed["output"].episode_csv is False
    assert observed["series_name"] == "evaluation"
    assert observed["run_name"] == "step_050000"
    assert observed["experiment"]["checkpoint_path"] == checkpoint
    assert observed["experiment"]["config_overwrite"] == {"paths": {"results_relpath": "results"}}
