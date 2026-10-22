"""Join checks use archived data and a nonphysical BaseEnv stub, never a real 24-hour FMU run."""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.envs.sim_env import SimEnv

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import replay_smoke
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_boundary import (
    boundary_preflight,
    save_boundary_diagnostics,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    ReplayScenarioManager,
    load_replay_dataset,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_evaluate import replay_agents
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    CONSUMERS,
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke_runtime import (
    advance_bounded,
    run_local_smoke,
)
from eta_factory_thermal_system_operation.tests.test_coupled_replay_evaluator import NonphysicalEnvironment
from eta_factory_thermal_system_operation.tests.test_replay_startup_context import first_consumer_bids
from eta_factory_thermal_system_operation.utils.mbc_utils.components.consumer import ConsumerAgent


@pytest.fixture(scope="module")
def dataset():
    return load_replay_dataset("S1", "ORIGINAL")


@pytest.fixture(scope="module")
def context(dataset):
    return load_startup_context(dataset)


@pytest.fixture(autouse=True)
def no_physical_execution(monkeypatch):
    monkeypatch.setenv("MAS_LEGACY_UFH_ICTM_X1000", "1")

    def forbid(*args, **kwargs):
        pytest.fail("These boundary tests must not initialize an FMU")

    monkeypatch.setattr(SimEnv, "_init_simulator", forbid)
    for name in ("play", "prepare_model", "_prepare_environments"):
        monkeypatch.setattr(replay_smoke.EtaCtrl, name, forbid)


def test_boundary_cli_is_dry_and_requires_separate_explicit_opt_in():
    args = replay_smoke.parse_args(["--scenario", "S1", "--first-day-boundary"])
    assert args.first_day_boundary
    assert not args.run_local_fmu
    assert not args.approve_boundary_run
    approved = replay_smoke.parse_args(
        ["--scenario", "S1", "--first-day-boundary", "--run-local-fmu", "--approve-boundary-run"]
    )
    assert approved.approve_boundary_run


@pytest.mark.parametrize(
    "argv",
    [
        ["--scenario", "S1", "--first-day-boundary", "--run-local-fmu"],
        ["--scenario", "S2", "--first-day-boundary"],
        ["--scenario", "S3", "--first-day-boundary"],
        ["--scenario", "S1", "--approve-boundary-run"],
        ["--scenario", "S3", "--run-local-fmu", "--approve-boundary-run"],
    ],
)
def test_boundary_execution_cannot_start_accidentally(argv):
    with pytest.raises(SystemExit):
        replay_smoke.parse_args(argv)


def test_programmatic_long_run_requires_approval_before_loading_or_writing(tmp_path):
    with pytest.raises(ValueError, match="separate explicit user approval"):
        run_local_smoke("S1", tmp_path, {"status": "READY"}, first_day_boundary=True)
    assert not list(tmp_path.iterdir())


def test_real_boundary_preflight_and_exact_configuration_without_fmu(dataset, monkeypatch):
    monkeypatch.setattr(replay_smoke, "load_replay_dataset", lambda *args, **kwargs: dataset)
    report = replay_smoke.inspect_smoke("S1", first_day_boundary=True)
    assert report["status"] == "READY"
    assert report["requested_duration_s"] == 88200
    assert report["step_budget"] == 490
    assert report["boundary_execution_approval_required"] is True
    assert report["simulation_executed"] is False
    assert report["completed_controller_steps"] == 0
    assert len(report["boundary_preflight"]["forecasts"]) == 18
    assert report["configured_initialization_and_environment"]["episode_duration"] == 88200
    assert report["boiler_dispatch_mode"] == "quantity_temperature"


def test_actual_day_mapping_and_forecast_products_keep_synthetic_time(dataset, context):
    report = boundary_preflight(dataset, context)
    assert report["last_original_minute"]["source_timestamp_utc"] == "2025-02-11T23:59:00+00:00"
    assert report["first_next_day_minute"]["source_timestamp_utc"] == "2025-09-08T00:00:00+00:00"
    assert report["first_next_day_minute"]["hour"] == 2
    assert report["first_next_day_minute"]["fmu_hour_synthetic_utc"] == 0
    for record in report["forecasts"]:
        origin = record["issued_at_s"]
        assert record["information_cutoff_s"] == origin - 60
        signal = CONSUMERS[record["agent"]]
        assert record["point_kw"] == dataset.minute_data[signal].iloc[(origin - 60) // 60]
        if origin == 82800:
            assert record["target_start_s"] == 86400
            assert record["target_end_s"] == 90000
            assert record["target_source_start_utc"] == "2025-09-08T00:00:00+00:00"
        if origin == 86400:
            assert record["history_source_timestamp_utc"] == "2025-02-11T23:59:00+00:00"
        if origin == 87300:
            assert record["history_source_timestamp_utc"] == "2025-09-08T00:14:00+00:00"


def test_unrevealed_next_source_day_cannot_affect_earlier_forecasts_or_bids(dataset, context):
    changed = copy.deepcopy(dataset)
    changed.minute_data.loc[changed.minute_data.index[1440] :, list(CONSUMERS.values())] = -9999.0
    before = boundary_preflight(dataset, context)
    after = boundary_preflight(changed, context)
    assert [r for r in before["forecasts"] if r["issued_at_s"] <= 86400] == [
        r for r in after["forecasts"] if r["issued_at_s"] <= 86400
    ]
    for origin in (82800, 85500, 86400):
        messages = []
        for source in (dataset, changed):
            _, consumers, history = first_consumer_bids(source, context)
            history.reveal_completed(origin)
            current = {}
            for name, consumer in consumers.items():
                consumer.scenario_time = origin
                orders = consumer.trade({"product_type": 900, "lead_time": 0})
                current[name] = [(order["order_type"], order["quantity"]) for order in orders]
            messages.append(current)
        assert messages[0] == messages[1]


def test_490_transitions_with_continuous_state_history_and_no_boundary_reset(dataset, context, tmp_path):
    class ClockedStub(NonphysicalEnvironment):
        def _reset(self, **kwargs):
            self.probe = 0
            return super()._reset(**kwargs)

        def _step(self):
            self.simulator.time += 180
            self.probe += 1
            self.state["nonphysical_continuity_probe"] = np.array([float(self.probe)])
            return super()._step()

    env = ClockedStub(ReplayScenarioManager(dataset))
    env.simulator = SimpleNamespace(time=0)
    env.model_parameters = {"test_only": 0}
    env.episode_duration, env.n_episode_steps, env.sim_steps_per_sample = 88200, 490, 1
    _, consumers, history = first_consumer_bids(dataset, context)
    controller = SimpleNamespace(time=0, traders=consumers)

    def control_rules(observation):
        if controller.time % 900 == 0:
            for consumer in consumers.values():
                consumer.scenario_time = controller.time
                consumer.trade({"product_type": 900, "lead_time": 0})
        controller.time += 180
        return np.array([0], dtype=np.float32)

    controller.control_rules = control_rules
    report = {}
    advance_bounded(env, controller, history, report, first_day_boundary=True)
    assert env.resets == 1
    assert env.n_steps == report["completed_controller_steps"] == 490
    assert history.revealed_until_s == report["simulated_duration_s"] == 88200
    assert len(env.state_log) == len(report["lifecycle"]) == 491
    assert [e["time_s"] for e in report["lifecycle"]] == list(range(0, 88201, 180))
    assert len({e["simulator_identity"] for e in report["lifecycle"]}) == 1
    assert [r["time_s"] for r in report["actions"]].count(86400) == 1
    assert env.state_log[480]["nonphysical_continuity_probe"].item() == 480
    assert env.state_log[481]["nonphysical_continuity_probe"].item() == 481
    assert report["applied_inputs"][479]["source_timestamp_utc"] == "2025-02-11T23:57:00+00:00"
    assert report["applied_inputs"][480]["source_timestamp_utc"] == "2025-09-08T00:00:00+00:00"
    before = [r for r in report["forecasts"] if r["forecast_issued_at_s"] == 86400]
    after = [r for r in report["forecasts"] if r["forecast_issued_at_s"] == 87300]
    assert len(before) == len(after) == 6
    assert {r["forecast_information_cutoff_s"] for r in before} == {86340}
    assert {r["forecast_information_cutoff_s"] for r in after} == {87240}
    pd.DataFrame(env.state_log).map(lambda x: np.asarray(x).item()).to_csv(
        tmp_path / "smoke_000-01_episode.csv", sep=";", decimal=","
    )
    pd.DataFrame(
        {"time": [85680, 86400, 87120], "market": ["HNHT", "HNLT", "HNHT"], "cleared_quantity": [1, 2, 3]}
    ).to_csv(tmp_path / "bidding_log.csv", index=False)
    save_boundary_diagnostics(tmp_path, dataset, report, history)
    states = pd.read_csv(tmp_path / "boundary_states.csv")
    assert 86400 in states.time_s.to_list()
    assert len(states) == 7
    assert pd.read_csv(tmp_path / "boundary_history_access.csv").as_of_s.max() <= 87000
    actions = pd.read_csv(tmp_path / "boundary_actions.csv")
    assert len(actions) == 7
    assert set(report["action_names"]) <= set(actions.columns)
    assert actions.loc[actions.time_s == 86400, report["action_names"]].eq(0).all().all()
    market = pd.read_csv(tmp_path / "boundary_market.csv")
    assert market.to_dict("records") == [{"time": 86400, "market": "HNLT", "cleared_quantity": 2}]


def test_dry_boundary_cli_does_not_create_results(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(replay_smoke, "OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr(replay_smoke, "inspect_smoke", lambda *args, **kwargs: {"status": "READY"})
    assert replay_smoke.main(["--scenario", "S1", "--first-day-boundary", "--verbose-json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["dry_run"]
    assert not report["boundary_execution_approved"]
    assert not list(tmp_path.iterdir())


def test_explicit_long_run_flags_reach_only_stub_executor(tmp_path, monkeypatch, capsys):
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (  # noqa: PLC0415
        replay_smoke_runtime as runtime,
    )

    monkeypatch.setattr(replay_smoke, "OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr(replay_smoke, "inspect_smoke", lambda *args, **kwargs: {"status": "READY"})
    called = []

    def stub(*args, **kwargs):
        called.append(kwargs)
        return {"status": "BLOCKED", "simulation_executed": False}

    monkeypatch.setattr(runtime, "run_local_smoke", stub)
    assert (
        replay_smoke.main(
            [
                "--scenario",
                "S1",
                "--first-day-boundary",
                "--run-local-fmu",
                "--approve-boundary-run",
                "--acknowledge-assumed-price-schedule",
                "--verbose-json",
            ]
        )
        == 2
    )
    assert called[0]["first_day_boundary"] is True
    assert called[0]["boundary_execution_approved"] is True
    assert json.loads(capsys.readouterr().out)["simulation_executed"] is False


def test_consumer_energy_ledger_rolls_once_using_elapsed_time_not_original_dates(dataset):
    config = replay_agents(dataset)
    cfg = next(a for a in config["agents"] if a["name"] == "StaticHeatingSystem")
    consumer = ConsumerAgent(cfg["name"], cfg["type"], cfg["config"], config["environment_specific"])
    consumer.setup_agent()
    power_key = cfg["config"]["base_config"]["env_inputs"]["fHeatEnergy"]
    for step, instant in enumerate(range(85500, 86401, 180)):
        consumer.get_state({"time": instant, "scenario_time": instant, power_key: -12.0}, step % 5)
    assert len(consumer.trading_table_longtime) == 2
    settled = consumer.trading_table_longtime[-1]
    assert settled["time"] == 86400
    assert settled["real_energy_neg"] == pytest.approx(3.0)
    assert settled["real_energy_pos"] == 0
    assert consumer.trading_table[0]["real_energy_neg"] == 0
    consumer.get_state({"time": 86580, "scenario_time": 86580, power_key: -12.0}, 1)
    assert consumer.trading_table[0]["real_energy_neg"] == pytest.approx(0.6)
