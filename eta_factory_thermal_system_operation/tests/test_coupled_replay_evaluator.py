"""Replay config and ETA-Ctrl's real BaseEnv/VecEnv with isolated, nonphysical transitions."""

from __future__ import annotations

import copy
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.envs import BaseEnv, StateConfig, StateVar
from eta_ctrl.envs.sim_env import SimEnv
from stable_baselines3.common.vec_env import DummyVecEnv

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import evaluate, replay_evaluate
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    ReplayScenarioManager,
    _validate_correction_audit,
    _validate_time_mapping,
    load_replay_dataset,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import (
    HEATING_NETWORKS_ROOT,
    MBC_AGENTS_CONFIG_PATH,
)

ROOT = HEATING_NETWORKS_ROOT / "data/generated_scenarios/MAS-PAPER-REVISION-A-2026-10-19-v1"


@pytest.fixture(scope="module")
def datasets():
    if not ROOT.is_dir():
        pytest.skip("Generated Phase-2A/2B bundles unavailable; actual replay integration cannot be tested")
    return {(s, v): load_replay_dataset(s, v) for s in ("S1", "S2", "S3") for v in ("ORIGINAL", "CORRECTED_AMBIENT")}


@pytest.mark.parametrize("scenario", ["S1", "S2", "S3"])
@pytest.mark.parametrize("variant", ["ORIGINAL", "CORRECTED_AMBIENT"])
def test_explicit_selection_and_all_physical_inputs(datasets, scenario, variant):
    dataset = datasets[scenario, variant]
    assert len(dataset.minute_data) == 10080
    assert len(dataset.minute_data.columns) == 37
    manager = ReplayScenarioManager(dataset)
    assert len(manager.scenarios) == 3360
    assert manager.scenarios.index.equals(dataset.minute_data.index[::3])
    mapping = dataset.provenance["scenario_input_mapping"]
    physical = [r for r in mapping if r["fmu_variable"]]
    assert len(physical) == 23
    for row in mapping:
        np.testing.assert_array_equal(
            manager.scenarios[row["scenario_id"]].to_numpy(),
            dataset.minute_data[row["source_column"]].iloc[::3].to_numpy(),
        )
    assert dataset.path.name == f"{scenario}.csv"
    assert manager.end_time - manager.start_time == pd.Timedelta(hours=168)
    assert dataset.minute_data.index[-1] - dataset.start == pd.Timedelta(seconds=604740)


def test_final_tick_boundary_is_observation_only_not_archived_last_minute(datasets):
    dataset = datasets["S2", "ORIGINAL"]
    manager = ReplayScenarioManager(dataset)
    signal = "inner_capillary_tube_mats_thermal_load"
    assert manager.scenarios.index[-1] - dataset.start == pd.Timedelta(seconds=604620)
    last = manager._get_data(3359, names=[signal])[signal]
    terminal = manager._get_data(3360, names=[signal])[signal]
    np.testing.assert_array_equal(last, terminal)
    assert last[0] == dataset.minute_data[signal].iloc[10077]
    terminal[0] = 999
    assert manager._get_data(3360, names=[signal])[signal][0] != 999
    assert len(manager.scenarios) == 3360
    assert len(dataset.minute_data) == 10080


def test_180_second_sampling_applies_only_two_of_the_six_ambient_corrections(datasets):
    original = ReplayScenarioManager(datasets["S2", "ORIGINAL"])
    corrected = ReplayScenarioManager(datasets["S2", "CORRECTED_AMBIENT"])
    changes = np.flatnonzero(original.scenarios.t_amb.to_numpy() != corrected.scenarios.t_amb.to_numpy())
    assert changes.tolist() == [1723, 1731]
    assert (changes * 180).tolist() == [310140, 311580]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("sampling_time_s", 60),
        ("boiler_dispatch_mode", "fixed_temperature"),
        ("forecast_provider", "persistence"),
        ("execution_enabled", True),
    ],
)
def test_replay_contract_does_not_silently_change_control_or_enable_forecasts(
    datasets, monkeypatch, tmp_path, key, value
):
    contract = json.loads(replay_evaluate.REPLAY_CONTRACT.read_text())
    contract[key] = value
    path = tmp_path / "unsupported.json"
    path.write_text(json.dumps(contract), encoding="utf-8")
    monkeypatch.setattr(replay_evaluate, "REPLAY_CONTRACT", path)
    dataset = datasets["S1", "ORIGINAL"]
    with pytest.raises(ValueError, match="Unsupported replay experiment contract"):
        replay_evaluate.replay_overwrite(dataset, ReplayScenarioManager(dataset))


def test_identical_initialization_configuration_across_data_variants(datasets):
    settings = []
    for variant in ("ORIGINAL", "CORRECTED_AMBIENT"):
        dataset = datasets["S2", variant]
        result = replay_evaluate.replay_overwrite(dataset, ReplayScenarioManager(dataset))
        result["settings"]["environment"].pop("scenario_manager")
        settings.append(result)
    assert settings[0] == settings[1]


@pytest.mark.parametrize(
    ("step", "duration"), [(-1, 1), (3361, 1), (3359, 2), (3360, 2), (0, 0), (0, -1), (1.5, 1), (True, 1)]
)
def test_lookup_cannot_roll_over_or_create_future_profile(datasets, step, duration):
    with pytest.raises(IndexError, match="Replay lookup"):
        ReplayScenarioManager(datasets["S1", "ORIGINAL"])._get_data(step, duration)


class NonphysicalEnvironment(BaseEnv):
    version = "unit-test-only"
    description = "Records exogenous inputs; no physical model, controller or FMU"

    def __init__(self, manager):
        self.resets = 0
        self.applied = []
        config = StateConfig(
            StateVar(
                name="load",
                is_agent_observation=True,
                from_scenario=True,
                scenario_id="static_heating_thermal_load",
                low_value=-100,
                high_value=100,
            ),
            StateVar(name="action", is_agent_action=True, low_value=0, high_value=1),
        )
        super().__init__(
            env_id=1,
            run_info=SimpleNamespace(name="nonphysical-unit-test"),
            state_config=config,
            sampling_time=180,
            episode_duration=604800,
            scenario_manager=manager,
        )

    def _reset(self, **kwargs):
        self.resets += 1
        return {}

    def _step(self):
        self.applied.append((self.n_steps * 180, self.state["load"].item()))
        return 0.0, False, False, {}

    def close(self):
        pass

    def render(self):
        pass


def test_real_base_env_steps_and_logs_once_across_every_day_join(datasets):
    manager = ReplayScenarioManager(datasets["S1", "ORIGINAL"])
    calls = []
    get_data = manager._get_data

    def trace(n_step, duration=1, names=None):
        calls.append(n_step)
        return get_data(n_step, duration, names)

    manager._get_data = trace
    env = NonphysicalEnvironment(manager)
    env.reset(seed=123)
    for step in range(3360):
        _, _, terminated, truncated, _ = env.step(np.array([0.0], dtype=np.float32))
        assert not terminated
        assert truncated == (step == 3359)
    assert env.resets == 1
    assert env.n_steps == 3360
    assert len(env.state_log) == 3361
    assert len(calls) == 6721  # Initial read + before/after every transition, per scenario-fed state variable.
    assert max(calls) == 3360
    assert [time for time, _ in env.applied] == list(range(0, 604800, 180))
    np.testing.assert_array_equal([value for _, value in env.applied], manager.scenarios.static_heating_thermal_load)
    for day in range(1, 7):
        assert env.applied[day * 480][0] == day * 86400


def test_standard_vecenv_post_terminal_reset_does_not_add_controller_action(datasets):
    env = NonphysicalEnvironment(ReplayScenarioManager(datasets["S1", "ORIGINAL"]))
    vector = DummyVecEnv([lambda: env])
    vector.reset()
    actions = 0
    done = False
    while not done:
        _, _, dones, info = vector.step(np.array([[0.0]], dtype=np.float32))
        actions += 1
        done = bool(dones[0])
    assert actions == 3360
    assert len(env.applied) == 3360
    assert env.resets == 2  # SB3 auto-resets AFTER completion, never at original-day joins.
    assert info[0]["terminal_observation"]["load"].item() == env.applied[-1][1]
    assert env.n_episodes == 1
    assert len(env.state_log_longtime[0]) == 3361
    vector.close()


def test_eta_ctrl_configuration_injection_and_json_logging_without_fmu_or_controller(datasets, monkeypatch, tmp_path):
    def forbid(*args, **kwargs):
        pytest.fail("Physical FMU or controller preparation must not occur")

    monkeypatch.setattr(SimEnv, "_init_simulator", forbid)
    monkeypatch.setattr(replay_evaluate.EtaCtrl, "play", forbid)
    monkeypatch.setattr(replay_evaluate.EtaCtrl, "prepare_model", forbid)
    monkeypatch.setattr(replay_evaluate.EtaCtrl, "_prepare_environments", forbid)
    baseline = json.loads((HEATING_NETWORKS_ROOT / "experiments/mbc/config.json").read_text())
    previous = {k: os.environ.get(k) for k in ("MBC_AGENTS_CONFIG_PATH", "MBC_SCENARIO_DATA_DIR", "MBC_EXPECT_MODE")}
    with replay_evaluate.prepare_replay(datasets["S2", "CORRECTED_AMBIENT"], tmp_path / "bids.csv") as prepared:
        config = prepared.experiment.config
        assert config.settings.environment["scenario_manager"] is prepared.manager
        assert config.settings.scenario_files is None
        assert config.settings.episode_duration == 604800
        assert config.settings.n_environments == config.settings.n_episodes_play == 1
        assert config.settings.environment["sampling_time"] == config.settings.sampling_time == 180
        assert config.settings.environment["sim_steps_per_sample"] == 1
        assert config.settings.agent["boiler_dispatch_mode"] == "quantity_temperature"
        assert config.setup.environment_class.__name__ == "HeatingNetworks"
        for key, value in baseline["settings"]["environment"].items():
            assert config.settings.environment[key] == value
        assert config.settings.seed == 123
        assert prepared.experiment._model is None
        assert prepared.experiment._environments is None
        encoded = json.dumps(config.model_dump(), default=repr)
        assert "ReplayScenarioManager" in encoded
        agents_path = Path(os.environ["MBC_AGENTS_CONFIG_PATH"])
        active = json.loads(agents_path.read_text())
        assert active["environment_specific"]["cost_electricity_csv"] == "S2.csv"
        assert active["environment_specific"]["scenario_data_dir"] == str(prepared.dataset.directory)
        for agent in active["agents"]:
            if agent["type"] == "consumer":
                assert agent["config"]["model_config"]["model_parameters"]["demand"] == "S2.csv"
                assert (
                    agent["config"]["model_config"]["model_parameters"]["forecast_provider"] == "legacy_scenario_window"
                )
        summary = prepared.summary()
        assert summary["simulation_executed"] is False
        assert summary["execution_enabled"] is False
        assert summary["forecast_semantics"] == "FUTURE_INFORMED_B0_NOT_CAUSAL"
    assert not agents_path.exists()
    assert previous == {key: os.environ.get(key) for key in previous}
    assert not (tmp_path / "bids.csv").exists()


def test_agents_change_only_explicit_data_paths(datasets):
    baseline = json.loads(MBC_AGENTS_CONFIG_PATH.read_text())
    expected = copy.deepcopy(baseline)
    dataset = datasets["S3", "ORIGINAL"]
    expected["environment_specific"].update(
        scenario_data_dir=str(dataset.directory), cost_electricity_csv="S3.csv", cost_fuel_csv="S3.csv"
    )
    for agent in expected["agents"]:
        if agent["type"] == "consumer":
            agent["config"]["model_config"]["model_parameters"]["demand"] = "S3.csv"
    assert replay_evaluate.replay_agents(dataset) == expected


def test_original_evaluator_defaults_unchanged(monkeypatch):
    monkeypatch.setattr("sys.argv", ["evaluate.py"])
    args = evaluate.parse_args()
    assert args.duration_hours == 24
    assert args.forecast_provider == "current"
    assert args.boiler_dispatch_mode == "fixed_temperature"
    assert args.scenario_start == "2024-11-01 00:00"


@pytest.mark.parametrize("field", ["source_timestamp_utc", "synthetic_time_s", "data_variant", "source_day_position"])
def test_wrong_calendar_or_variant_mapping_rejected_even_with_matching_csv_shape(datasets, field):
    dataset = copy.deepcopy(datasets["S2", "ORIGINAL"])
    dataset.source_mapping.loc[0, field] = "wrong"
    with pytest.raises(ValueError, match="mapping mismatch"):
        _validate_time_mapping(dataset)


@pytest.mark.parametrize("field", ["source_timestamp_utc", "synthetic_time_s", "original_value_c", "protocol_version"])
def test_audit_cannot_disagree_with_the_frozen_source_mapping(datasets, field):
    dataset = datasets["S2", "CORRECTED_AMBIENT"]
    audit = json.loads((dataset.directory / "correction_audit.json").read_text())
    audit[0][field] = "wrong"
    with pytest.raises(ValueError, match="Correction audit/source mapping mismatch"):
        _validate_correction_audit(audit, dataset.manifest)


@pytest.mark.parametrize(
    "defect", ["missing-minute", "duplicate-time", "missing-column", "variant", "manifest", "hash"]
)
def test_incompatible_inputs_rejected_before_evaluator_construction(datasets, tmp_path, defect):
    dataset = datasets["S1", "ORIGINAL"]
    directory = tmp_path / "ORIGINAL"
    shutil.copytree(dataset.directory, directory)
    path = directory / "S1.csv"
    if defect in ("missing-minute", "duplicate-time", "missing-column"):
        frame = pd.read_csv(path, sep=";", decimal=",")
        if defect == "missing-minute":
            frame = frame.iloc[1:]
        elif defect == "duplicate-time":
            frame.loc[1, "Time (UTC)"] = frame.loc[0, "Time (UTC)"]
        else:
            frame = frame.drop(columns="t_amb")
        frame.to_csv(path, sep=";", decimal=",", index=False)
    else:
        metadata = json.loads((directory / "provenance.json").read_text())
        if defect == "variant":
            metadata["data_variant"] = "CORRECTED_AMBIENT"
        elif defect == "manifest":
            metadata["manifest_identity"] = "unapproved"
        else:
            metadata["scenarios"][0]["data_sha256"] = "0" * 64
        (directory / "provenance.json").write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match=r"hash|provenance|variant"):
        load_replay_dataset("S1", "ORIGINAL", directory=directory)


def test_unimplemented_provider_not_quietly_activated(datasets, monkeypatch, tmp_path):
    config = json.loads(MBC_AGENTS_CONFIG_PATH.read_text())
    next(a for a in config["agents"] if a["type"] == "consumer")["config"]["model_config"]["model_parameters"][
        "forecast_provider"
    ] = "persistence"
    path = tmp_path / "agents.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(replay_evaluate, "MBC_AGENTS_CONFIG_PATH", path)
    with pytest.raises(ValueError, match="Causal replay provider not implemented"):
        replay_evaluate.replay_agents(datasets["S1", "ORIGINAL"])
