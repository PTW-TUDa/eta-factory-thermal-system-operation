"""Automatic baseline wiring and W&B compatibility with the IQL sweep."""

from pathlib import Path
from types import SimpleNamespace

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import automatic_baseline
from eta_factory_thermal_system_operation.utils.evaluation_utils import wandb_reporting
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import (
    EpisodeResult,
    EvaluationResult,
    aggregate_metrics,
)


def test_baseline_uses_automatic_config_and_sweep_scenario(monkeypatch) -> None:
    captured = {}
    monkeypatch.setattr(automatic_baseline, "EtaCtrl", lambda **kwargs: captured.update(kwargs) or "experiment")

    def evaluate(self, experiment, **kwargs) -> None:
        assert experiment == "experiment"
        assert self.scenario.name == "sequential_14_day"
        assert self.output.plots is False
        assert self.output.episode_csv is False
        assert kwargs["series_name"] == "iql_automatic_baseline"
        assert kwargs["run_name"] == "sequential_14_day"
        callback = kwargs["callbacks"][0]
        assert callback.project == "iql_hnht_only"
        assert callback.entity == "ETA-Research-Factory"
        assert callback.run is None
        assert "baseline" in callback.tags

    monkeypatch.setattr(automatic_baseline.HNHTEvaluationRunner, "evaluate", evaluate)
    automatic_baseline.main()
    assert captured["config_relpath"] == "experiments/automatic"
    settings = captured["config_overwrite"]["settings"]
    assert settings["n_environments"] == 21
    assert settings["n_episodes_play"] == 21
    assert settings["sampling_time"] == 180
    assert settings["episode_duration"] == 1209600
    assert settings["use_random_time_slice"] is False
    assert settings["environment"]["episode_starts"] == {"method": "sequential", "n_environments": 21}
    assert settings["seed"] == 123
    assert settings["environment"]["storage_initialization"]["method"] == "sample_csv_row"
    assert settings["environment"]["fmu_parameters"]["distribution"] == "uniform"


def test_standalone_upload_uses_sweep_metric_names_and_finishes_run(monkeypatch, tmp_path: Path) -> None:
    logged = []
    options = {}
    finished = []
    definitions = []

    class Config(dict):
        def update(self, values, **kwargs) -> None:
            super().update(values)

    run = SimpleNamespace(
        config=Config(),
        summary={},
        log=logged.append,
        define_metric=lambda *args, **kwargs: definitions.append((args, kwargs)),
        finish=lambda: finished.append(True),
    )
    monkeypatch.setattr(wandb_reporting, "WANDB_ROOT", tmp_path / "wandb")
    monkeypatch.setattr(
        wandb_reporting,
        "wandb",
        SimpleNamespace(init=lambda **kwargs: options.update(kwargs) or run, Table=lambda dataframe: dataframe),
    )
    episodes = [
        EpisodeResult(
            1,
            1,
            {},
            {"reward_total": 10, "reward_gas_costs": 2, "costs": {"costs_of_thermal_energy": {"value": 0.1}}},
        )
    ]
    result = EvaluationResult(
        "randomized_7_day", 123, 1, {}, episodes, aggregate_metrics(episodes, {}), tmp_path / "result.json"
    )
    callback = automatic_baseline.AutomaticBaselineWandbCallback(
        project="iql_hnht_only",
        entity="ETA-Research-Factory",
        series_name="iql_automatic_baseline",
        run_name="randomized_7_day",
        tags=["baseline", "automatic"],
    )
    callback.on_evaluation_end(result)
    assert options["project"] == "iql_hnht_only"
    assert options["name"] == "iql_automatic_baseline/randomized_7_day"
    assert "sweep_id" not in options
    assert run.summary["eval_primary/reward_total"] == 10
    assert run.summary["eval_primary/best_reward_total"] == 10
    assert run.summary["eval_primary/costs_of_thermal_energy"] == 0.1
    assert run.summary["eval_reward/reward_gas_costs"] == 2
    assert run.config["controller"] == "automatic"
    assert logged[-1]["trainer/step"] == 0
    assert (("eval_primary/*",), {"step_metric": "trainer/step"}) in definitions
    assert finished == [True]
    assert callback.run is None
