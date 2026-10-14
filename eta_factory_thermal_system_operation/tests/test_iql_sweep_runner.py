from __future__ import annotations

import math
from pathlib import Path
from types import SimpleNamespace
from typing import Self

import yaml

from eta_factory_thermal_system_operation.agents.offline_rl.iql import callbacks, sweep_runner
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


class _FakeRun:
    def __init__(self, config: dict) -> None:
        self.id = "fake-run-id"
        self.config = config
        self.summary: dict = {}
        self.logged: list[dict] = []
        self.exit_code: int | None = None

    def define_metric(self, *args, **kwargs) -> None:
        del args, kwargs

    def log(self, values: dict) -> None:
        self.logged.append(values)

    def log_artifact(self, artifact) -> None:
        del artifact

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        self.exit_code = 0 if exc_type is None else 1
        return False


class _FakeWandb:
    def __init__(self, run_config: dict) -> None:
        self.run_config = run_config
        self.runs: list[_FakeRun] = []
        self.init_kwargs: list[dict] = []

    def init(self, **kwargs) -> _FakeRun:
        self.init_kwargs.append(kwargs)
        self.runs.append(_FakeRun(dict(self.run_config)))
        return self.runs[-1]

    def sweep(self, sweep_config: dict, **kwargs) -> str:
        del sweep_config, kwargs
        return "fake-sweep-id"

    def agent(self, sweep_id: str, *, function, count: int, **kwargs) -> None:
        del sweep_id, kwargs
        for _ in range(count):
            function()

    class Artifact:
        def __init__(self, **kwargs) -> None:
            self.files: list[str] = []

        def add_file(self, path: str) -> None:
            self.files.append(path)


def _runner(tmp_path: Path, evaluate_checkpoint) -> sweep_runner.IQLSweepRunner:
    sweep_path = tmp_path / "sweep.yaml"
    sweep_path.write_text(yaml.safe_dump(yaml.safe_load(sweep.IQL_ROOT.joinpath("sweeps/sweep.yaml").read_text())))
    return sweep_runner.IQLSweepRunner(
        dataset_path=tmp_path / "dataset.npz",
        sweep_config_path=sweep_path,
        results_root=tmp_path / "results",
        sweep_name="test_sweep",
        wandb_destination=sweep_runner.WandbDestination(project="test", entity=None, directory=tmp_path),
        evaluate_checkpoint=evaluate_checkpoint,
        evaluation_interval=50_000,
        objective_metric="eval_primary/reward_total",
        evaluation_prefixes=("eval_primary",),
    )


def test_sweep_trial_keeps_best_checkpoint_outside_training_folder(monkeypatch, tmp_path: Path) -> None:
    run_config = {
        "n_steps": 200_000,
        "log_interval": 100,
        "seed": 123,
        "architecture_space": {
            "layer_count": [2],
            "hidden_dim": [50, 100],
            "activation": ["relu", "tanh"],
            "layer_norm": [True, False],
        },
    }
    fake_wandb = _FakeWandb(run_config)
    monkeypatch.setattr(sweep_runner, "wandb", fake_wandb)
    monkeypatch.setattr(callbacks, "wandb", fake_wandb)
    observed: dict = {}

    class _Trainer:
        def save(self, path: Path) -> Path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(path.name)
            return path

    def fake_train_iql(**kwargs) -> tuple:
        observed.update(kwargs)
        for step in (50_000, 100_000, 150_000, 200_000):
            kwargs["on_evaluation"](_Trainer(), step)
        return _Trainer(), [{"step": 200_000.0}]

    costs = iter([5.0, 3.0, float("nan"), 4.0])

    def evaluate_checkpoint(checkpoint: Path, trial_results: Path, step: int) -> dict[str, float]:
        assert checkpoint.parent == trial_results / "training"
        return {"eval_primary/reward_total": next(costs)}

    monkeypatch.setattr(sweep_runner, "train_iql", fake_train_iql)
    runner = _runner(tmp_path, evaluate_checkpoint)
    (tmp_path / "results" / "test_sweep" / "004").mkdir(parents=True)

    runner.run_sweep(sweep_id="fake-sweep-id", count=1)

    trial = tmp_path / "results" / "test_sweep" / "005"
    assert fake_wandb.init_kwargs[0]["name"] == "test_sweep/005"
    assert fake_wandb.runs[0].exit_code == 0
    assert observed["n_steps"] == 200_000
    assert observed["config_values"]["actor"].hidden_dims[0] in (50, 100)
    assert sorted(path.name for path in (trial / "training").iterdir()) == [
        f"step_{step:06d}.pt" for step in (50_000, 100_000, 150_000, 200_000)
    ]
    assert (trial / "model.pt").read_text() == "step_100000.pt"
    assert (trial / "training_history.json").is_file()
    best = [row for row in fake_wandb.runs[0].logged if "eval_primary/best_reward_total" in row]
    assert [(row["eval_primary/best_reward_total"], row["eval_primary/best_step"]) for row in best] == [
        (5.0, 50_000),
        (3.0, 100_000),
    ]
    assert fake_wandb.runs[0].summary["eval_primary/best_reward_total"] == 3.0


def test_hnht_sweep_evaluator_uses_sequential_scenario(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sweep, "HNHT_ROOT", tmp_path)
    observed: dict = {}

    def fake_evaluate(checkpoint: Path, **kwargs) -> dict[str, float]:
        observed.update(checkpoint=checkpoint, **kwargs)
        return {"eval_primary/reward_total": 42.0}

    monkeypatch.setattr(sweep, "evaluate_iql_checkpoint", fake_evaluate)
    checkpoint = tmp_path / "results" / "training" / "step_050000.pt"

    metrics = sweep.evaluate_sweep_checkpoint(checkpoint, tmp_path / "results", 50_000)

    assert metrics == {"eval_primary/reward_total": 42.0}
    assert observed["scenario_name"] == "sequential_14_day"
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
