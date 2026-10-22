"""NONPHYSICAL weekly-runner validation. Fixed state stubs are not thermal simulation evidence."""

from __future__ import annotations

import json
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs.sim_env import SimEnv

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (
    replay_week as week,
    replay_week_runtime as runtime,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis import load_saved_run
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    CONSUMERS,
    ReplayObservationHistory,
    bind_startup_history,
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import (
    bind_market_contract,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.tests.test_hnht_hnlt_mbc_logging import (
    _observation,
    _snapshot,
    controller_factory as logging_controller_factory,
)


@pytest.fixture(autouse=True)
def forbid_physical_execution(monkeypatch):
    monkeypatch.setenv("MAS_LEGACY_UFH_ICTM_X1000", "1")

    def forbidden(*args, **kwargs):
        pytest.fail("Weekly tests must not instantiate or step a physical FMU")

    for name in ("_init_simulator", "step"):
        monkeypatch.setattr(SimEnv, name, forbidden)
    for name in ("prepare_model", "_prepare_environments", "play"):
        monkeypatch.setattr(EtaCtrl, name, forbidden)


@pytest.fixture(scope="module")
def dataset():
    return load_replay_dataset("S1", "ORIGINAL")


@pytest.fixture(scope="module")
def context(dataset):
    return load_startup_context(dataset)


@pytest.fixture
def offline_case(monkeypatch, tmp_path, dataset, context):
    controller = logging_controller_factory.__wrapped__(monkeypatch, tmp_path)(tmp_path / "bidding_log.csv")
    controller.component_action_adapter = MBCComponentActionAdapter(
        controller.action_names, boiler_dispatch_mode="quantity_temperature"
    )
    controller.boiler_diagnostics = True
    history = ReplayObservationHistory(dataset, context)
    bind_startup_history(controller, dataset, history)
    bind_market_contract(controller, dataset, acknowledge_assumed_schedule=True)
    env = NonphysicalEnvironment(controller, dataset, tmp_path)
    yield env, controller, history, tmp_path
    controller.close_bidding_log()


class NonphysicalEnvironment:
    """Constant, explicitly synthetic measurements, no Modelica physics or FMU allocation."""

    episode_duration, sampling_time, n_episode_steps, sim_steps_per_sample = 604800, 180, 3360, 1
    render_mode = None

    def __init__(self, controller, dataset, directory):
        self.path_fmu = week.HEATING_NETWORKS_ROOT / "environment/eta_heating_networks.fmu"
        self.controller, self.directory = controller, directory
        self.scenario_manager = SimpleNamespace(dataset=dataset)
        schema = pd.read_csv(week.HEATING_NETWORKS_ROOT / "experiments/mbc/state_variables.csv", sep=";")
        bounds = schema.set_index("name").loc[controller.action_names]
        self.state_config = SimpleNamespace(actions=controller.action_names, vars={})
        self.action_space = SimpleNamespace(
            shape=(len(controller.action_names),), low=bounds.low_value.to_numpy(), high=bounds.high_value.to_numpy()
        )
        self.state = dict.fromkeys(schema.name, 0.0) | _observation(controller, 0)
        self.model_parameters = {}
        self.state_log, self.n_steps, self.resets, self.initializations = [], 0, 0, 0
        self.render_calls, self.closed = 0, False

    def get_external_inputs(self):
        raise AssertionError("Nonphysical stub does not assemble native inputs")

    def _init_simulator(self):
        self.initializations += 1
        self.simulator = SimpleNamespace(time=0)

    def reset(self, seed):
        assert seed == 123
        assert self.resets == 0
        self.resets += 1
        self._init_simulator()
        self.state_log.append(dict(self.state))
        return dict(self.state), {}

    def step(self, action):
        assert self.n_steps < 3360
        self.n_steps += 1
        self.simulator.time += 180
        self.state_log.append(dict(self.state))
        return dict(self.state), 0.0, False, self.n_steps == 3360, {}

    def _get_and_save_state_log(self):
        result = pd.DataFrame(self.state_log)
        result.to_csv(self.directory / "NONPHYSICAL_episode.csv", index=False)
        return result

    def render(self):
        self.render_calls += 1

    def close(self):
        self.closed = True


def test_real_preflight_is_dry_and_weekly_not_smoke(tmp_path, monkeypatch):
    target = week.OUTPUT_ROOT / f"dry-{tmp_path.name}"
    monkeypatch.setattr(week, "OUTPUT_ROOT", target)
    report = week.inspect_week()
    assert report["status"] == "READY"
    assert report["simulation_executed"] is False
    assert report["step_budget"] == 3360
    assert (
        report["requested_duration_s"]
        == report["configured_initialization_and_environment"]["episode_duration"]
        == 604800
    )
    assert report["provider"] == "persistence"
    assert report["physical_execution_approved"] is False
    assert report["tariff_policy"]["price_information_policy"] == "assumed_exogenous_known_ahead_tariff_v1"
    assert report["tariff_policy"]["historical_publication_availability"] == "NOT_VERIFIED"
    assert report["git"]["commit"]
    assert len(report["source_days_utc"]) == 7
    assert not target.exists()


@pytest.mark.parametrize(
    "flags",
    [
        [],
        ["--approve-weekly-run"],
        ["--run-local-fmu"],
        ["--run-local-fmu", "--approve-weekly-run"],
        ["--run-local-fmu", "--acknowledge-assumed-price-schedule"],
        ["--scenario", "S2", "--run-local-fmu", "--approve-weekly-run", "--acknowledge-assumed-price-schedule"],
        ["--scenario", "S3", "--run-local-fmu", "--approve-weekly-run", "--acknowledge-assumed-price-schedule"],
    ],
)
def test_cli_guards_never_dispatch_an_unapproved_run(monkeypatch, flags):
    execution = Mock(side_effect=AssertionError("Unapproved physical dispatch"))
    monkeypatch.setattr(runtime, "run_week", execution)
    monkeypatch.setattr(week, "inspect_week", lambda *a: {"status": "READY", "simulation_executed": False})
    assert week.main(flags) == (0 if not flags else 2)
    execution.assert_not_called()


def test_programmatic_run_cannot_bypass_approval(monkeypatch):
    monkeypatch.setattr(runtime, "inspect_week", lambda *a: pytest.fail("Unapproved preflight/creation"))
    with pytest.raises(ValueError, match="separately approved"):
        runtime.run_week({"scenario": "S1", "variant": "ORIGINAL"})


def test_verbose_console_does_not_dump_lifecycle_rows(monkeypatch, capsys):
    monkeypatch.setattr(week, "inspect_week", lambda *a: {"status": "READY", "lifecycle": [object()] * 3361})
    assert week.main(["--verbose-json"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert "lifecycle" not in output
    assert output["trace_rows_in_file"]["lifecycle"] == 3361


def test_full_week_actual_controller_with_fixed_nonphysical_observations(offline_case, monkeypatch):
    env, controller, history, directory = offline_case
    report = {"evidence_kind": "NONPHYSICAL_TEST", "simulation_executed": False}
    milestones = []
    runtime.advance_week(env, controller, history, report, milestones.append)
    assert milestones == [0, 840, 1680, 2520, 3360]
    assert env.n_steps == 3360
    assert len(env.state_log) == 3361
    assert env.resets == env.initializations == 1
    assert controller.time == env.simulator.time == history.revealed_until_s == 604800
    assert report["actions"][-1]["time_s"] == 604620
    for second in range(86400, 604800, 86400):
        assert sum(row["time_s"] == second for row in report["lifecycle"]) == 1
        assert len({row["simulator_identity"] for row in report["lifecycle"]}) == 1
    calls = Mock(wraps=runtime.finalize_replay_market)
    monkeypatch.setattr(runtime, "finalize_replay_market", calls)
    runtime.complete_week(env, controller, history, directory, report)
    calls.assert_called_once()
    before = _snapshot(controller)
    runtime.finalize_replay_market(controller, pd.DataFrame(env.state_log), directory)
    assert _snapshot(controller) == before
    assert env.n_steps == 3360
    assert env.resets == 1
    assert report["status"] == "COMPLETE"
    assert report["simulation_executed"] is False  # Explicitly not a physical result.
    assert env.render_calls == 1
    quality = json.loads((directory / "thermal_quality.json").read_text())
    assert quality["operating_quality"] == "NOT ASSESSED"
    assert quality["network_bound_exceedance_duration_s"] is None
    assert quality["market_balancing"]["HNHT"]["completed_intervals"] == 672
    assert quality["market_balancing"]["HNLT"]["completed_intervals"] == 672
    assert len(controller.market_episode_contract.offers) == 1176
    assert sum(row["eligible"] for row in controller.market_episode_contract.offers) == 1173
    assert max(row["end_s"] for row in controller.market_episode_contract.price_reads) <= 604800
    assert {row["agent"] for row in report["forecasts"]} == set(CONSUMERS)
    assert all(row["forecast_information_cutoff_s"] < row["forecast_issued_at_s"] for row in report["forecasts"])


@pytest.mark.parametrize("failure", ["history", "solver", "nonfinite", "initialization", "interrupt"])
def test_loop_failures_cannot_trigger_terminal_settlement(offline_case, monkeypatch, failure):
    env, controller, history, directory = offline_case
    if failure == "history":
        monkeypatch.setattr(history, "historical_observations", lambda *a: (_ for _ in ()).throw(ValueError("history")))
    elif failure == "solver":
        monkeypatch.setattr(env, "step", lambda *a: (_ for _ in ()).throw(RuntimeError("solver")))
    elif failure == "nonfinite":
        env.state["nonfinite_probe"] = np.nan
    elif failure == "initialization":
        monkeypatch.setattr(env, "reset", lambda **k: (_ for _ in ()).throw(RuntimeError("initialization")))
    else:
        monkeypatch.setattr(env, "step", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(
        (ValueError, RuntimeError, KeyboardInterrupt), match=r"history|solver|Nonfinite|initialization|^$"
    ):
        runtime.advance_week(env, controller, history, {}, lambda *a: None)
    with pytest.raises(ValueError, match="incomplete physical week"):
        runtime.complete_week(env, controller, history, directory, {})
    assert not (directory / "terminal_market_audit.json").exists()


@pytest.mark.parametrize("failure", ["initialization", "interrupt", "solver", "output", "partial_export"])
def test_outer_failure_preserves_receipt_and_closes_resources(offline_case, monkeypatch, failure):
    env, controller, _history, directory = offline_case
    monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)
    monkeypatch.setattr(
        runtime,
        "inspect_week",
        lambda *a: {"status": "READY", "scenario": "S1", "variant": "ORIGINAL", "execution_provenance": {}},
    )
    monkeypatch.setattr(runtime, "new_directory", lambda *a: directory)
    monkeypatch.setattr(runtime, "HeatingNetworks", NonphysicalEnvironment)  # Explicit orchestration stub only.

    class Experiment:
        model = controller
        environments = SimpleNamespace(envs=[SimpleNamespace(unwrapped=env)])

        def prepare_run(self, **kwargs):
            if failure == "output":
                raise OSError("output failed")

        def _prepare_environments(self, **kwargs):
            if failure == "initialization":
                raise RuntimeError("init failed")

        def prepare_model(self):
            return None

    @contextmanager
    def prepared(*args):
        yield Experiment()

    monkeypatch.setattr(runtime, "prepare_week", prepared)
    # The real history/market binding is exercised by the full-loop test, not repeated on the prebound fixture.
    monkeypatch.setattr(runtime, "bind_startup_history", lambda *a: None)
    monkeypatch.setattr(runtime, "bind_market_contract", lambda *a, **k: None)

    def fail_after_reset(*args):
        env.reset(seed=123)
        if failure == "partial_export":
            monkeypatch.setattr(env, "_get_and_save_state_log", lambda: (_ for _ in ()).throw(OSError("disk full")))
        if failure == "solver":
            raise RuntimeError("solver failed")
        raise KeyboardInterrupt()

    monkeypatch.setattr(runtime, "advance_week", fail_after_reset)
    result = runtime.run_week(
        {"scenario": "S1", "variant": "ORIGINAL"},
        run_local_fmu=True,
        approve_weekly_run=True,
        acknowledge_assumed_schedule=True,
    )
    assert result["status"] in ("FAIL", "INCOMPLETE")
    assert (directory / "weekly_run.json").exists()
    assert not (directory / "terminal_market_audit.json").exists()
    assert result["history_revealed_until_s"] == 0
    if failure in ("interrupt", "solver", "partial_export"):
        assert env.closed
        assert result["environment_reset_calls"] == result["simulator_initialization_calls"] == 1
    if failure == "partial_export":
        assert any("disk full" in error for error in result["output_errors"])


def test_quality_report_on_saved_physical_boundary_without_rerun():
    directory = (
        week.HEATING_NETWORKS_ROOT
        / "results/replay_physical_smoke"
        / ("S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261020T153438_219980Z_69fc3871")
    )
    saved = load_saved_run(directory)
    before = (directory / "smoke_000-01_episode.csv").read_bytes()
    quality = runtime.quality_report(saved.episode, saved.actions, saved.config, saved.traces["market"])
    assert quality["operating_quality"] == "NOT ASSESSED"
    assert quality["network_bound_exceedance_duration_s"] is None
    assert quality["temperature_statistics"]["HNLT_localState_fUpperTemperature"]["max"] == pytest.approx(
        55.2379, abs=1e-3
    )
    assert quality["existing_constraint_review"]["hp_component_interlocks"][0]["outside_samples"] == 2
    assert (directory / "smoke_000-01_episode.csv").read_bytes() == before
