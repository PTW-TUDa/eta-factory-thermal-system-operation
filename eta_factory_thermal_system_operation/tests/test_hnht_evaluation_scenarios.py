"""Checks for reusable HNHT episode sampling and evaluation reporting."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.core import EtaCtrl

import main as launcher
from eta_factory_thermal_system_operation.eta_hnht_only.environment import eta_hnht_only_sim
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation import scenario_evaluation
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import (
    load_evaluation_scenario,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.evaluation import (
    INVALID_METRIC_VALUES,
    EpisodeEvaluator,
)
from eta_factory_thermal_system_operation.utils.evaluation_utils import runner, wandb_reporting
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import (
    EpisodeResult,
    EvaluationResult,
    aggregate_metrics,
)
from eta_factory_thermal_system_operation.utils.evaluation_utils.sampling import (
    CsvStorageTemperatureSampler,
    FmuParameters,
    FmuParameterSampler,
    StorageInitialization,
    StorageTemperatureSampler,
)
from eta_factory_thermal_system_operation.utils.rl_utils import wandb_functions

INITIAL_TEMPERATURE_COLUMNS_TO_STORAGE = {
    "HNHT_localState_fLowerTemperature": "buffer_lower",
    "HNHT_localState_fMidTemperature": "buffer_mid",
    "HNHT_localState_fUpperTemperature": "buffer_upper",
    "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature": "vsi_lower",
    "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature": "vsi_mid",
    "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature": "vsi_upper",
}


def test_classic_scenario_preserves_fixed_fourteen_day_evaluation() -> None:
    settings = load_evaluation_scenario("single_14_day").config_overwrite()["settings"]
    assert settings["scenario_time_begin"] == "2025-09-26 00:00"
    assert settings["use_random_time_slice"] is False
    assert settings["episode_duration"] == 14 * 24 * 3600
    assert settings["sampling_time"] == 180
    assert settings["scenario_files"][0]["path"] == "ETAFactory_HNHT_ScenarioData.csv"
    assert settings["environment"]["storage_initialization"]["values"]["buffer_upper"] == 60
    assert "render_plots" not in settings["environment"]


def test_randomized_scenario_disables_plots_without_disabling_summaries() -> None:
    scenario = load_evaluation_scenario("randomized_7_day")
    settings = runner.EvaluationRunner(scenario).config_overwrite()["settings"]
    assert settings["episode_duration"] == 7 * 24 * 3600
    assert settings["n_episodes_play"] == 32
    assert settings["n_environments"] == 16
    assert settings["scenario_files"][0]["path"] == "ETAFactory_HNHT_ScenarioData.csv"
    environment = settings["environment"]
    assert environment["render_plots"] is False
    assert environment["save_evaluation_summary"] is True


def test_sequential_scenario_fits_exactly_twenty_one_fourteen_day_windows() -> None:
    scenario = load_evaluation_scenario("sequential_14_day")
    settings = runner.EvaluationRunner(scenario).config_overwrite()["settings"]
    assert settings["episode_duration"] == 14 * 24 * 3600
    assert settings["use_random_time_slice"] is False
    assert settings["n_episodes_play"] == settings["n_environments"] == 21
    assert settings["environment"]["episode_starts"] == {"method": "sequential", "n_environments": 21}
    assert settings["environment"]["storage_initialization"]["path"].endswith("storage_initial_temperatures.csv")
    # ETA Ctrl requires one sampling step of scenario data beyond each episode.
    span = pd.Timestamp(settings["scenario_time_end"]) - pd.Timestamp(settings["scenario_time_begin"])
    required = pd.Timedelta(seconds=settings["episode_duration"] + settings["sampling_time"])
    assert (span - required) // pd.Timedelta(seconds=settings["episode_duration"]) + 1 == 21

    overridden = runner.EvaluationRunner(scenario).config_overwrite({"settings": {"n_environments": 7}})["settings"]
    assert overridden["environment"]["episode_starts"]["n_environments"] == 7


@pytest.mark.parametrize("n_environments", [21, 7])
@pytest.mark.parametrize("total_length", [295 * 480, 295 * 480 + 1])
def test_sequential_episode_starts_cover_non_overlapping_windows(n_environments: int, total_length: int) -> None:
    env = object.__new__(eta_hnht_only_sim.HeatingNetworkHighTemperature)
    env.n_episode_steps = 14 * 480
    env.sampling_time = 180
    env.scenario_manager = SimpleNamespace(
        total_df_length=total_length,
        scenario_steps=env.n_episode_steps + 1,
        use_random_time_slice=False,
        start_time=datetime(2024, 8, 10, tzinfo=UTC),
    )
    env.sequential_n_environments = env._sequential_start_workers(
        {"method": "sequential", "n_environments": n_environments}
    )
    offsets = []
    for episode in range(21 // n_environments):
        for env_id in range(1, n_environments + 1):
            env.env_id, env.n_episodes = env_id, episode
            offsets.append(env._sequential_episode_offset())
    assert sorted(offsets) == [window * env.n_episode_steps for window in range(21)]
    assert max(offsets) + env.scenario_manager.scenario_steps <= total_length

    env._scenario_offset = max(offsets)
    env.evaluation_episode_context = {}
    env.n_steps = env.n_steps_longtime = 0
    assert env._episode_context()["episode_start_time"] == "2025-05-17T00:00:00+00:00"

    # The vectorizer's reset after the final episode wraps instead of reading beyond the data.
    env.env_id, env.n_episodes = 1, 21 // n_environments
    assert env._sequential_episode_offset() == 0


def test_sequential_episode_starts_replace_eta_ctrl_offset(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    monkeypatch.setattr(eta_hnht_only_sim.SimEnv, "set_scenario_state", lambda self, reset=False: calls.append(reset))
    env = object.__new__(eta_hnht_only_sim.HeatingNetworkHighTemperature)
    env.sequential_n_environments = 21
    env._sequential_episode_offset = lambda: 6720
    env.set_scenario_state(reset=True)
    assert env._scenario_offset == 6720
    assert calls == [False]

    env.sequential_n_environments = None
    env.set_scenario_state(reset=True)
    assert calls == [False, True]


@pytest.mark.parametrize(
    ("episode_starts", "random_slice", "match"),
    [
        ({"method": "sequential", "n_environments": 21}, True, "use_random_time_slice"),
        ({"method": "sequential"}, False, "positive n_environments"),
        ({"method": "shuffled"}, False, "Unknown episode start method"),
    ],
)
def test_invalid_sequential_episode_starts_are_rejected(episode_starts: dict, random_slice: bool, match: str) -> None:
    env = object.__new__(eta_hnht_only_sim.HeatingNetworkHighTemperature)
    env.scenario_manager = SimpleNamespace(use_random_time_slice=random_slice)
    with pytest.raises(ValueError, match=match):
        env._sequential_start_workers(episode_starts)
    assert env._sequential_start_workers(None) is None


def test_launcher_applies_selected_scenario_after_script_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_init(
        _instance: Any,
        config_name: str,
        root_path: Path | None = None,
        config_overwrite: dict[str, Any] | None = None,
        config_relpath: Path | None = None,
    ) -> None:
        captured.update(config_name=config_name, overwrite=config_overwrite)

    monkeypatch.setattr(EtaCtrl, "__init__", fake_init)
    monkeypatch.setattr(scenario_evaluation, "load_evaluation_scenario", scenario_evaluation.load_evaluation_scenario)
    launcher.install_scenario_override("randomized_7_day")
    EtaCtrl("config", config_overwrite={"settings": {"n_environments": 1, "agent": {"keep": True}}})

    settings = captured["overwrite"]["settings"]
    assert settings["n_environments"] == 16
    assert settings["agent"]["keep"] is True
    assert settings["scenario_files"][0]["path"] == "ETAFactory_HNHT_ScenarioData.csv"
    assert scenario_evaluation.HNHTEvaluationRunner("single_14_day").scenario.name == "randomized_7_day"

    EtaCtrl("config")
    assert captured["overwrite"]["settings"]["n_environments"] == 16


def test_csv_sampler_keeps_six_temperatures_from_one_row(tmp_path: Path) -> None:
    columns = list(INITIAL_TEMPERATURE_COLUMNS_TO_STORAGE)
    csv_path = tmp_path / "temperatures.csv"
    csv_path.write_text(
        ";".join(["time", *columns])
        + "\n"
        + ";".join(["first", *(["50,0"] * len(columns))])
        + "\n"
        + ";".join(["second", *(["60,0"] * len(columns))])
        + "\n",
        encoding="utf-8",
    )
    sampler = CsvStorageTemperatureSampler(csv_path, "degC", INITIAL_TEMPERATURE_COLUMNS_TO_STORAGE)
    temperatures, source = sampler.sample(np.random.default_rng(123))
    assert set(temperatures) == set(INITIAL_TEMPERATURE_COLUMNS_TO_STORAGE.values())
    assert set(temperatures.values()) in ({50.0}, {60.0})
    assert source["time"] in {"first", "second"}


def test_fmu_parameter_ranges_are_independent_and_leave_unlisted_values_fixed(tmp_path: Path) -> None:
    baseline = {"a": 100.0, "b": 200.0, "fixed": 30.0}
    path = tmp_path / "baseline.json"
    path.write_text(json.dumps({"fmu_parameters": baseline}), encoding="utf-8")
    sampler = FmuParameterSampler(FmuParameters("baseline.json", "uniform", {"a": [-5, 5], "b": [10, 10]}), tmp_path)
    first = np.random.default_rng(123)
    second = np.random.default_rng(123)
    for _ in range(10):
        sampled = sampler.sample(first)
        assert sampled == sampler.sample(second)
        assert 95 <= sampled["a"] <= 105
        assert sampled["b"] == pytest.approx(220)
        assert sampled["fixed"] == 30
    assert json.loads(path.read_text())["fmu_parameters"] == baseline
    fixed = FmuParameterSampler(FmuParameters("baseline.json"), tmp_path)
    before = first.bit_generator.state
    assert fixed.sample(first) == baseline
    assert first.bit_generator.state == before


class FakeConfig(dict):
    def update(self, *args: Any, **kwargs: Any) -> None:
        kwargs.pop("allow_val_change", None)
        super().update(*args, **kwargs)


class FakeWandbRun:
    def __init__(self) -> None:
        self.config = FakeConfig()
        self.summary: dict[str, float] = {}
        self.logged: list[dict[str, Any]] = []
        self.finish_calls = 0

    def define_metric(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def log(self, values: dict[str, Any]) -> None:
        self.logged.append(values)

    def finish(self) -> None:
        self.finish_calls += 1


@pytest.mark.parametrize("upload_error", [False, True])
def test_evaluation_callback_owns_standalone_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, upload_error: bool
) -> None:
    wandb_run = FakeWandbRun()
    init_options: list[dict[str, Any]] = []

    def init(**kwargs: Any) -> FakeWandbRun:
        init_options.append(kwargs)
        return wandb_run

    monkeypatch.setattr(wandb_reporting, "WANDB_ROOT", tmp_path / "wandb")
    monkeypatch.setattr(wandb_reporting, "wandb", SimpleNamespace(init=init, Table=lambda dataframe: dataframe))
    callback = wandb_reporting.WandbEvaluationCallback(
        project="evaluation_project", entity="research", series_name="automatic", run_name="seed_123", tags=["test"]
    )
    assert not init_options
    episodes = [EpisodeResult(1, 1, {}, {"reward_total": 10})]
    result = EvaluationResult(
        "single_14_day", 123, 1, {}, episodes, aggregate_metrics(episodes, {}), tmp_path / "x.json"
    )
    if upload_error:

        def fail(_values: dict[str, Any]) -> None:
            raise RuntimeError("W&B upload failed")

        wandb_run.log = fail  # type: ignore[method-assign]
        with pytest.raises(RuntimeError, match="W&B upload failed"):
            callback.on_evaluation_end(result)
    else:
        callback.on_evaluation_end(result)
        assert wandb_run.summary["eval/reward_total"] == 10
    assert len(init_options) == 1
    assert init_options[0]["name"] == "automatic/seed_123"
    assert init_options[0]["project"] == "evaluation_project"
    assert init_options[0]["entity"] == "research"
    assert init_options[0]["tags"] == ["test"]
    assert wandb_run.finish_calls == 1
    assert callback.run is None


def test_evaluation_callback_requires_a_run_or_project() -> None:
    with pytest.raises(ValueError, match="Provide a W&B run or a project"):
        wandb_reporting.WandbEvaluationCallback()


@pytest.mark.parametrize("upload", [False, True])
@pytest.mark.parametrize("parallel", [False, True])
@pytest.mark.parametrize("callback_error", [False, True])
def test_runner_saves_local_results_before_optional_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, upload: bool, parallel: bool, callback_error: bool
) -> None:
    scenario = load_evaluation_scenario("single_14_day")
    scenario = replace(scenario, settings=scenario.config_overwrite()["settings"], root_path=tmp_path)
    evaluation = runner.EvaluationRunner(scenario)
    overwrite = evaluation.config_overwrite(
        {
            "settings": {
                "n_episodes_play": 1 if parallel else 2,
                "n_environments": 2 if parallel else 1,
            }
        }
    )
    if parallel:
        assert overwrite["setup"]["vectorizer_import"].endswith("SubprocVecEnv")
    settings = SimpleNamespace(**overwrite["settings"], model_dump=lambda **kwargs: overwrite["settings"])

    class FakeExperiment:
        config = SimpleNamespace(settings=settings, results_path=tmp_path / "results")

        def play(self, *, series_name: str, run_name: str) -> None:
            output = self.config.results_path / series_name
            output.mkdir(parents=True)
            self.run_info = SimpleNamespace(series_results_path=output)
            for index, reward in ((1, 10), (2, 20)):
                worker = index if parallel else 1
                local_episode = 0 if parallel else index - 1
                EpisodeResult(
                    episode=local_episode,
                    environment=worker,
                    context={"episode_start_time": f"2025-09-{index:02d}", "completion_step": index},
                    metrics={
                        "reward_total": reward,
                        "reward_gas_costs": reward / 2,
                        "costs": {"costs_total": {"value": reward * 3, "unit": "EUR"}},
                    },
                ).save(output / f"{run_name}_{local_episode:03d}-{worker:02d}_episode_result.json")

    monkeypatch.setattr(wandb_reporting, "wandb", SimpleNamespace(Table=lambda dataframe: dataframe))
    wandb_run = FakeWandbRun()
    callback = wandb_reporting.WandbEvaluationCallback(wandb_run)

    class CheckSavedResult:
        def on_evaluation_end(self, result: EvaluationResult) -> None:
            assert EvaluationResult.load(result.report_path) == result
            if upload:
                callback.on_evaluation_end(result)
            if callback_error:
                raise RuntimeError("Upload failed")

    experiment = FakeExperiment()
    if callback_error:
        with pytest.raises(RuntimeError, match="Upload failed"):
            evaluation.evaluate(
                experiment, series_name="test_series", run_name="test_run", callbacks=[CheckSavedResult()]
            )
        result = EvaluationResult.load(tmp_path / "results/test_series/test_run_evaluation.json")
    else:
        result = evaluation.evaluate(
            experiment, series_name="test_series", run_name="test_run", callbacks=[CheckSavedResult()]
        )
    assert result.summary["reward_total"].mean == 15
    assert result.summary["reward_total"].std == 5
    assert result.summary["reward_gas_costs"].mean == 7.5
    assert result.summary["costs/costs_total"].mean == 45
    assert len(result.episodes) == 2
    assert result.episodes_requested == (1 if parallel else 2)
    assert [row.environment for row in result.episodes] == ([1, 2] if parallel else [1, 1])
    assert not list(result.report_path.parent.glob("*_evaluation_summary.json"))
    if upload:
        assert [item["eval/episode"] for item in wandb_run.logged[:2]] == [1, 2]
        assert wandb_run.summary["eval/mean/reward_total"] == 15
        assert wandb_run.summary["eval/reward_total"] == 15
        table = wandb_run.logged[-1]["eval/episodes"]
        assert "eta_episode" not in table.columns
        assert list(table["episode"]) == [1, 2]
    else:
        assert not wandb_run.logged
    assert wandb_run.finish_calls == 0
    with pytest.raises(FileExistsError, match="Results already exist"):
        evaluation.evaluate(experiment, series_name="test_series", run_name="test_run")


def test_episode_results_cannot_be_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "episode.json"
    result = EpisodeResult(0, 1, {"completion_step": 10}, {"reward_total": 1})
    result.save(path)
    with pytest.raises(FileExistsError):
        result.save(path)


def test_existing_sweep_reports_all_evaluation_episodes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wandb_run = FakeWandbRun()
    monkeypatch.setattr(wandb_functions, "WANDB_ROOT", tmp_path / "wandb")
    monkeypatch.setattr(wandb_functions, "wandb", SimpleNamespace(init=lambda **kwargs: wandb_run, config={}))
    monkeypatch.setattr(wandb_reporting, "wandb", SimpleNamespace(Table=lambda dataframe: dataframe))

    class FakeExperiment:
        def __init__(self, *, config_overwrite: dict, **kwargs: Any) -> None:
            values = {"seed": 123, **config_overwrite["settings"]}
            self.config = SimpleNamespace(
                results_path=tmp_path / "results",
                settings=SimpleNamespace(**values, model_dump=lambda **kwargs: values),
            )

        def learn(self, **kwargs: Any) -> None:
            pass

        def play(self, *, series_name: str, run_name: str) -> None:
            directory = self.config.results_path / series_name
            directory.mkdir(parents=True)
            self.run_info = SimpleNamespace(series_results_path=directory)
            for worker, reward in [(1, 10), (2, 30)]:
                EpisodeResult(0, worker, {"completion_step": 10}, {"reward_total": reward}).save(
                    directory / f"{run_name}_000-{worker:02d}_episode_result.json"
                )

    sweep = wandb_functions.WandbSweep(
        root_path=tmp_path,
        ctrl_config_name="config",
        ctrl_config_overwrite_learn={"settings": {}},
        ctrl_config_overwrite_play={"settings": {"n_environments": 2, "n_episodes_play": 2}},
        sweep_config={},
        project="caller_project",
    )
    sweep.ctrl_class = FakeExperiment
    sweep._make_train_func()()
    assert wandb_run.summary["eval/reward_total"] == 20
    assert wandb_run.summary["eval/std/reward_total"] == 10
    assert wandb_run.summary["eval/episodes_completed"] == 2
    assert len(list((tmp_path / "results").rglob("*_episode_result.json"))) == 2


@pytest.mark.parametrize("plots", [False, True])
@pytest.mark.parametrize("csv", [False, True])
def test_environment_output_options_preserve_metrics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, plots: bool, csv: bool
) -> None:
    evaluations = []

    class FakeEvaluator:
        def __init__(self, **kwargs: Any) -> None:
            self.steps = kwargs["episode_steps"]

        def evaluate_hnht_only_episode(self) -> dict:
            evaluations.append(self.steps)
            return {"episode_progress": {"completed_fraction": {"value": 100.0, "unit": "%"}}}

    class FakePlotter:
        def __init__(self, **kwargs: Any) -> None:
            pass

        def render_hnht_only_sim_episode(self, *, save_name: Path) -> None:
            (tmp_path / save_name).touch()

        def render_hnht_only_evaluation_metrics(self, *, save_name: Path, episode_evaluation_dict: dict) -> None:
            (tmp_path / save_name).touch()

    monkeypatch.setattr(eta_hnht_only_sim, "EpisodeEvaluator", FakeEvaluator)
    monkeypatch.setattr(eta_hnht_only_sim, "Plotter", FakePlotter)
    monkeypatch.setattr(eta_hnht_only_sim, "MetricRender", FakePlotter)
    monkeypatch.setattr(eta_hnht_only_sim, "maybe_render_mbc_bidding_plots_after_episode", lambda **kwargs: None)
    env = object.__new__(eta_hnht_only_sim.HeatingNetworkHighTemperature)
    env.run_info = SimpleNamespace(name="run", series_results_path=tmp_path)
    env.n_episodes, env.env_id, env.n_steps, env.n_steps_longtime = 0, 1, 2, 0
    env.sampling_time, env.episode_duration = 180, 360
    env.scenario_manager = SimpleNamespace(start_time=datetime(2025, 9, 26, tzinfo=UTC))
    env._scenario_offset = 0
    env.evaluation_episode_context = {"initial_temperatures_degC": {"buffer_upper": 60}}
    env.state_log = [{"reward_total": 0}, {"reward_total": 2}, {"reward_total": 3}]
    env.save_evaluation_summary, env.render_plots, env.save_episode_csv = True, plots, csv
    env.real_scenario_path = None
    env._save_completed_episode_evaluation()
    env.render()
    payload = json.loads((tmp_path / "run_000-01_episode_result.json").read_text())
    assert payload["metrics"]["reward_total"] == 5
    assert payload["metrics"]["episode_progress"]["completed_fraction"]["value"] == 100
    assert payload["context"]["episode_steps"] == 2
    assert evaluations == [2]
    assert len(list(tmp_path.glob("*.csv"))) == int(csv)
    assert len(list(tmp_path.glob("*.png"))) == int(plots)
    assert len(list(tmp_path.glob("*.pdf"))) == int(plots)
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_online_completion_uses_actual_steps_and_csv_evaluation_retains_its_convention() -> None:
    data = pd.DataFrame({"terminate_step": [0] * 11})
    evaluator = EpisodeEvaluator(None, data, 180, 1800, episode_steps=10)
    assert evaluator._episode_progress()["completed_fraction"] == 100
    evaluator = EpisodeEvaluator(None, data, 180, 1800, episode_steps=4)
    assert evaluator._episode_progress()["completed_fraction"] == 40
    historical = EpisodeEvaluator(None, data, 180, 1800)
    assert historical._episode_progress()["completed_fraction"] == 90


@pytest.mark.parametrize(("unit", "bounds"), [("degC", [40, 60]), ("Kelvin", [313.15, 333.15])])
def test_storage_ranges_convert_to_environment_degc(unit: str, bounds: list[float], tmp_path: Path) -> None:
    config = StorageInitialization(method="uniform", temperature_unit=unit, ranges={"storage": bounds})
    sampler = StorageTemperatureSampler(config, tmp_path, {"storage"})
    first, second = np.random.default_rng(123), np.random.default_rng(123)
    for _ in range(10):
        sample = sampler.sample(first)
        assert sample == sampler.sample(second)
        assert 40 <= sample.temperatures["storage"] <= 60
        assert sample.to_kelvin()["storage"] == pytest.approx(sample.temperatures["storage"] + 273.15)


def test_invalid_storage_ranges_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Invalid range"):
        StorageInitialization(method="uniform", ranges={"storage": [60, 40]}).resolved(tmp_path)


def test_csv_kelvin_and_repeatable_draws_with_environment_seed(tmp_path: Path) -> None:
    path = tmp_path / "profiles.csv"
    path.write_text("upper;lower\n323,15;303,15\n333,15;313,15\n", encoding="utf-8")
    sampler = CsvStorageTemperatureSampler(path, "Kelvin", {"upper": "top", "lower": "bottom"})
    first = np.random.default_rng(123)
    second = np.random.default_rng(123)
    for _ in range(10):
        temperatures, source = sampler.sample(first)
        assert (temperatures, source) == sampler.sample(second)
        assert temperatures["top"] - temperatures["bottom"] == pytest.approx(20)
        assert 50 <= temperatures["top"] <= 60


@pytest.mark.parametrize(("unit", "value"), [("degC", 60), ("Kelvin", 333.15)])
def test_fixed_storage_uses_scalars_without_rng_draws(tmp_path: Path, unit: str, value: float) -> None:
    sampler = StorageTemperatureSampler(
        StorageInitialization(method="fixed", temperature_unit=unit, fixed_values={"storage": value}),
        tmp_path,
        {"storage"},
    )
    rng = np.random.default_rng(123)
    before = rng.bit_generator.state
    sample = sampler.sample(rng)
    assert sample.temperatures["storage"] == pytest.approx(60)
    assert sample.to_kelvin()["storage"] == pytest.approx(333.15)
    assert rng.bit_generator.state == before


def test_switching_initialization_method_ignores_inherited_inactive_fields(tmp_path: Path) -> None:
    config = StorageInitialization(method="fixed", fixed_values={"storage": 60}, ranges={"storage": [10, 20]})
    resolved = config.resolved(tmp_path)
    assert "ranges" not in resolved
    assert StorageTemperatureSampler(config, tmp_path, {"storage"}).sample(np.random.default_rng(123)).temperatures == {
        "storage": 60
    }


def test_storage_sampler_csv_method_returns_profile_and_source(tmp_path: Path) -> None:
    path = tmp_path / "profiles.csv"
    path.write_text("time;upper;lower\nrecorded;60;40\n", encoding="utf-8")
    sampler = StorageTemperatureSampler(
        StorageInitialization(
            method="sample_csv_row", path="profiles.csv", columns_to_storage={"upper": "top", "lower": "bottom"}
        ),
        tmp_path,
        {"top", "bottom"},
    )
    sample = sampler.sample(np.random.default_rng(123))
    assert sample.temperatures == {"top": 60, "bottom": 40}
    assert sample.source == {"row_index": 0, "time": "recorded"}


@pytest.mark.parametrize("metric", list(INVALID_METRIC_VALUES))
def test_aggregation_excludes_only_declared_unavailable_values(metric: str) -> None:
    episodes = [
        EpisodeResult(index, 1, {}, {metric: value, "reward_total": -1.0, "costs/costs_total": -1.0})
        for index, value in enumerate([-1.0, 0.0, 4.0])
    ]
    summary = aggregate_metrics(episodes, INVALID_METRIC_VALUES)
    assert summary[metric].mean == 2
    assert summary[metric].std == 2
    assert summary[metric].count == 2
    assert summary[metric].excluded == 1
    assert summary["reward_total"].mean == -1
    assert summary["reward_total"].count == 3
    assert summary["costs/costs_total"].mean == -1
    assert episodes[0].metrics[metric] == -1


def test_unavailable_only_metric_has_no_fabricated_mean() -> None:
    metric = "wear_and_tear/chp1_mean_runtime"
    summary = aggregate_metrics([EpisodeResult(0, 1, {}, {metric: -1.0})], INVALID_METRIC_VALUES)
    assert summary[metric].count == 0
    assert summary[metric].mean is None
    assert summary[metric].std is None


def test_unavailable_only_metric_clears_previous_wandb_summary(tmp_path: Path, monkeypatch) -> None:
    run = FakeWandbRun()
    metric = "costs/costs_of_thermal_energy"
    run.summary[f"eval/{metric}"] = 0.1
    monkeypatch.setattr(wandb_reporting, "wandb", SimpleNamespace(Table=lambda dataframe: dataframe))
    episodes = [EpisodeResult(1, 1, {}, {metric: float("nan")})]
    result = EvaluationResult(None, 123, 1, {}, episodes, aggregate_metrics(episodes, {}), tmp_path / "report.json")
    wandb_reporting.WandbEvaluationCallback(run=run).on_evaluation_end(result)
    assert run.summary[f"eval/{metric}"] is None
    assert run.summary[f"eval/n/{metric}"] == 0
    assert run.summary[f"eval/n_excluded/{metric}"] == 1


def test_fixed_json_values_round_trip_without_changing_schema(tmp_path: Path) -> None:
    data = {"method": "fixed", "temperature_unit": "degC", "values": {"storage": 60}}
    config = StorageInitialization.from_dict(data)
    assert config.fixed_values == {"storage": 60}
    assert config.resolved(tmp_path) == data
    sample = StorageTemperatureSampler(config, tmp_path, {"storage"}).sample(np.random.default_rng(123))
    assert sample.temperatures == {"storage": 60}
    assert data["values"] == {"storage": 60}
