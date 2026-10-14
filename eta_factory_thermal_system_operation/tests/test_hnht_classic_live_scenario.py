"""Classic scenario equivalence and live wiring without plant connections."""

from __future__ import annotations

import csv
import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest
from eta_ctrl.envs import LiveEnv
from eta_ctrl.util.utils import deep_mapping_update

import main as launcher
from eta_factory_thermal_system_operation.eta_hnht_only.environment import eta_hnht_only_live
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import (
    HNHTEvaluationRunner,
    load_evaluation_scenario,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.automatic import live as automatic
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc import live as mbc
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mpc import evaluate as mpc
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import (
    evaluate_classic_3_day,
    live as iql,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.ppo.masked import live as ppo
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    DRLAgentDiscreteActionMap,
    DRLAgentMultiDiscreteActionMap,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT


def read_config(relative: str) -> dict:
    config = json.loads((HNHT_ROOT / relative / "config_live.json").read_text(encoding="utf-8"))
    # EtaCtrl defaults to a fixed start when the setting is omitted.
    config["settings"].setdefault("use_random_time_slice", False)
    return config


def read_interface(relative: str) -> list[dict]:
    with (HNHT_ROOT / relative).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=";"))


def test_classic_pair_has_identical_data_and_three_day_period() -> None:
    live = load_evaluation_scenario("classic_3_day_live")
    simulation = load_evaluation_scenario("classic_3_day_simulation")
    for name in (
        "scenario_time_begin",
        "scenario_time_end",
        "episode_duration",
        "scenario_files",
        "use_random_time_slice",
    ):
        assert live.settings[name] == simulation.settings[name]
    assert live.settings["use_random_time_slice"] is False
    assert live.settings["episode_duration"] == 72 * 3600
    assert live.settings["scenario_files"][0]["path"] == "ETAFactory_HNHT_ScenarioData_LiveScenario.csv"
    assert live.settings["environment"] == {"scenario_time_begin": "2026-01-01 00:00"}
    settings = HNHTEvaluationRunner("classic_3_day_simulation").config_overwrite()["settings"]
    assert settings["use_random_time_slice"] is False
    assert settings["n_environments"] == settings["n_episodes_play"] == 1
    assert settings["sampling_time"] == 180
    assert settings["environment"]["storage_initialization"]["method"] == "fixed"
    assert settings["environment"]["fmu_parameters"]["distribution"] == "fixed"


def test_live_scenario_is_excluded_from_simulation_runner_and_launcher() -> None:
    with pytest.raises(ValueError, match="simulation scenario"):
        HNHTEvaluationRunner("classic_3_day_live")
    assert "classic_3_day_live" not in launcher.available_scenarios()
    assert "classic_3_day_simulation" in launcher.available_scenarios()


def test_iql_live_interface_matches_simulation_and_existing_connector() -> None:
    live_rows = read_interface("experiments/rl/iql/state_variables_live.csv")
    sim_rows = read_interface("experiments/rl/iql/state_variables_simulation.csv")
    for role in ("is_agent_action", "is_agent_observation"):
        assert {r["name"] for r in live_rows if r[role] == "True"} == {r["name"] for r in sim_rows if r[role] == "True"}
    config = read_config("experiments/rl/iql")
    assert config["setup"]["norm_wrapper_obs"] is False
    assert config["setup"]["norm_wrapper_reward"] is False
    assert config["settings"]["environment"]["consider_algorithm_permission"] is True
    connector = json.loads((HNHT_ROOT / "environment/live_config/glt_hnht_only_actions.json").read_text())
    system = connector["system"][0]
    nodes = {f"{system['name']}.{node['name']}" for node in system["nodes"]}
    assert {row["ext_id"] for row in live_rows if row["ext_id"]} <= nodes
    assert all(value is False for value in system["actions"]["close"].values())
    actions = [row["name"] for row in live_rows if row["is_agent_action"] == "True"]
    discrete = DRLAgentDiscreteActionMap(actions)
    multidiscrete = DRLAgentMultiDiscreteActionMap(actions)
    for action in range(81):
        np.testing.assert_array_equal(
            discrete.map_action(action), multidiscrete.map_action(discrete.decode_action(action))
        )


@pytest.mark.parametrize("module", [automatic, ppo, mpc])
def test_existing_live_effective_settings_are_preserved(module, monkeypatch) -> None:
    captured = {}

    class Experiment:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def play(self, **kwargs):
            captured["play"] = kwargs

    @contextmanager
    def confirmation():
        captured["confirmed"] = True
        yield

    monkeypatch.setattr(module, "live_system_confirmation", confirmation)
    if module is ppo:
        monkeypatch.setattr(module, "MaskableEtaCtrl", Experiment)
        module.main()
        expected = read_config("experiments/rl/ppo/vanilla")
        original_overrides = {
            "setup": {
                "agent_import": "sb3_contrib.ppo_mask.MaskablePPO",
                "policy_import": "sb3_contrib.ppo_mask.MultiInputPolicy",
            },
            "settings": {
                "episode_duration": 259200,
                "agent": {
                    "gamma": 0.99,
                    "n_steps": 64,
                    "ent_coef": 0,
                    "max_grad_norm": 2,
                    "gae_lambda": 0.8,
                    "batch_size": 256,
                    "n_epochs": 20,
                    "clip_range": 0.4,
                    "vf_coef": 0.5,
                    "policy_kwargs": {"net_arch": [256, 128, 64], "activation_fn": ppo.th.nn.ReLU},
                },
            },
        }
    else:
        monkeypatch.setattr(module, "EtaCtrl", Experiment)
        if module is mpc:
            monkeypatch.setattr(module, "log_add_filehandler", lambda **kwargs: None)
            module.run_variants(["28_5h_variable_18_36_18"], run_timestamp="test", live=True)
            expected = read_config("experiments/mpc")
            original_overrides = {"settings": mpc.MPC_VARIANTS["28_5h_variable_18_36_18"]}
        else:
            module.main()
            expected = read_config("experiments/automatic")
            original_overrides = {"settings": {"episode_duration": 259200}}
    assert captured["confirmed"]
    assert deep_mapping_update(expected, captured["config_overwrite"]) == deep_mapping_update(
        expected, original_overrides
    )


def test_mbc_live_uses_shared_three_day_scenario(monkeypatch) -> None:
    captured = {}

    @contextmanager
    def confirmation():
        captured["confirmed"] = True
        yield

    class Experiment:
        def __init__(self, **kwargs):
            assert captured["confirmed"]
            captured.update(kwargs)

        def play(self, **kwargs):
            assert kwargs == {"series_name": mbc.SERIES_NAME, "run_name": mbc.RUN_NAME}

    monkeypatch.setattr(mbc, "live_system_confirmation", confirmation)
    monkeypatch.setattr(mbc, "EtaCtrl", Experiment)
    monkeypatch.setattr(mbc, "_ensure_default_bidding_log_path", lambda *_args: None)
    monkeypatch.setattr(mbc, "_apply_mbc_controller_env", lambda *_args: None)
    monkeypatch.setattr(mbc, "_ensure_package_on_sys_path", lambda *_args: None)
    mbc.main()
    scenario = load_evaluation_scenario("classic_3_day_live").config_overwrite()
    assert captured["config_overwrite"] == scenario
    config = read_config("experiments/mbc")
    assert config["settings"]["episode_duration"] == 259200
    assert config["settings"]["scenario_time_end"] == "2026-01-04 23:00"
    assert deep_mapping_update(config, scenario) == config


def test_iql_live_confirms_before_construction(monkeypatch, tmp_path: Path) -> None:
    checkpoint = tmp_path / "model.pt"
    checkpoint.touch()
    events = []
    monkeypatch.setattr(iql, "CHECKPOINT_PATH", checkpoint)

    @contextmanager
    def confirmation():
        events.append("confirmed")
        yield

    class Experiment:
        def __init__(self, **kwargs):
            assert events == ["confirmed"]
            assert kwargs["config_name"] == "config_live"
            assert kwargs["checkpoint_path"] == checkpoint
            assert kwargs["config_overwrite"]["settings"]["episode_duration"] == 259200
            events.append("constructed")

        def play(self, **kwargs):
            events.append("played")

    monkeypatch.setattr(iql, "live_system_confirmation", confirmation)
    monkeypatch.setattr(iql, "IQLEtaCtrl", Experiment)
    iql.main()
    assert events == ["confirmed", "constructed", "played"]


def test_iql_simulation_entry_uses_classic_scenario(monkeypatch, tmp_path: Path) -> None:
    checkpoint = tmp_path / "model.pt"
    checkpoint.touch()
    captured = {}
    monkeypatch.setattr(evaluate_classic_3_day, "CHECKPOINT_PATH", checkpoint)
    monkeypatch.setattr(evaluate_classic_3_day, "RUN_NAME", "preview")
    monkeypatch.setattr(
        evaluate_classic_3_day, "evaluate_iql_checkpoint", lambda path, **kwargs: captured.update(kwargs)
    )
    evaluate_classic_3_day.main()
    assert captured["scenario_name"] == "classic_3_day_simulation"
    assert captured["run_name"] == "preview"
    assert captured["output"].plots
    assert captured["output"].episode_csv


def test_permission_check_retains_parent_connection_failure(monkeypatch) -> None:
    env = object.__new__(eta_hnht_only_live.HeatingNetworkHighTemperatureLive)
    env.consider_algorithm_permission = True
    env.n_steps = 1
    env.state = {"Strategy_localState_bAlgorithmPermission_HNHT": np.array([True])}
    env.previous_state = env.state.copy()
    monkeypatch.setattr(LiveEnv, "_step", lambda self: (0, True, False, {}))
    monkeypatch.setattr(env, "_convert_temp_limits_from_str_to_float", lambda: None)
    monkeypatch.setattr(env, "_calc_additional_state_variables", lambda: None)
    monkeypatch.setattr(env, "calc_reward", lambda: 0)
    assert env._step()[1] is True
