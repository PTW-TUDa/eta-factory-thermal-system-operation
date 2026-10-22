"""Read-only preflight tests. No FMU execution or causal controller validation is claimed."""

from __future__ import annotations

import json
import os
import socket
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.envs.sim_env import SimEnv

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import replay_smoke
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    ReplayScenarioManager,
    load_replay_dataset,
)
from eta_factory_thermal_system_operation.tests.test_coupled_replay_evaluator import NonphysicalEnvironment
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.contracts import DemandForecastRequest
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.data_sources import SimulationScenarioDataSource
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.providers import PersistenceForecastProvider

ENV_KEYS = ("MBC_AGENTS_CONFIG_PATH", "MBC_SCENARIO_DATA_DIR", "MBC_EXPECT_MODE", "MBC_BIDDING_LOG_PATH")


@pytest.fixture(scope="module")
def datasets():
    return {name: load_replay_dataset(name, "ORIGINAL") for name in ("S1", "S2", "S3")}


@pytest.fixture(autouse=True)
def forbid_runtime(monkeypatch):
    monkeypatch.setenv("MAS_LEGACY_UFH_ICTM_X1000", "1")

    def forbid(*args, **kwargs):
        pytest.fail("Preflight must not prepare environments/models, initialize an FMU or access plant equipment")

    for name in ("play", "prepare_model", "_prepare_environments"):
        monkeypatch.setattr(replay_smoke.EtaCtrl, name, forbid)
    monkeypatch.setattr(SimEnv, "_init_simulator", forbid)
    monkeypatch.setattr(SimulationScenarioDataSource, "oracle_target_values", forbid)
    monkeypatch.setattr(socket.socket, "connect", forbid)
    monkeypatch.setattr(socket, "create_connection", forbid)


def test_cli_defaults_to_dry_run_and_no_duration_override():
    args = replay_smoke.parse_args(["--scenario", "S1"])
    assert not args.run_local_fmu
    assert args.variant == "ORIGINAL"
    assert replay_smoke.parse_args(["--scenario", "S2", "--run-local-fmu"]).run_local_fmu


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--scenario", "S4"],
        ["--scenario", "S1", "--variant", "CORRECTED_AMBIENT"],
        ["--scenario", "S1", "--duration-hours", "168"],
        ["--scenario", "S1", "--live"],
    ],
)
def test_unsupported_scope_is_rejected(argv):
    with pytest.raises(SystemExit):
        replay_smoke.parse_args(argv)


@pytest.mark.parametrize("scenario", ["S1", "S2", "S3"])
def test_actual_preflight_is_ready_without_physics_with_original_inputs(datasets, monkeypatch, scenario):
    monkeypatch.setattr(replay_smoke, "load_replay_dataset", lambda *args, **kwargs: datasets[scenario])
    before = {key: os.environ.get(key) for key in ENV_KEYS}
    report = replay_smoke.inspect_smoke(scenario)
    assert json.loads(json.dumps(report))["status"] == "READY"
    assert report["status"] == "READY"
    assert report["completed_controller_steps"] == report["simulated_duration_s"] == 0
    assert not report["simulation_executed"]
    assert report["physical_diagnostics"] is None
    assert report["requested_duration_s"] == report["step_budget"] * report["sampling_time_s"] == 1800
    assert report["boiler_dispatch_mode"] == "quantity_temperature"
    assert report["seed"] == 123
    assert len(report["initial_archived_physical_inputs"]) == 23
    inputs = {row["source_column"]: row["source_value"] for row in report["initial_archived_physical_inputs"]}
    assert inputs["inner_capillary_tube_mats_thermal_load"] == pytest.approx(
        {"S1": -39.00372314453125, "S2": -40.53828811645508, "S3": 0.0}[scenario]
    )
    assert report["fmu_sha256"] == datasets[scenario].manifest["physical_initialization"]["fmu_sha256"]
    assert report["source_day_utc"] == {"S1": "2025-02-11", "S2": "2025-03-18", "S3": "2025-05-08"}[scenario]
    assert len(report["candidate_persistence_startup"]) == 24
    assert {row["status"] for row in report["candidate_persistence_startup"]} == {"AVAILABLE"}
    assert {tuple(row["history_window_s"]) for row in report["candidate_persistence_startup"]} == {(-60, 0)}
    assert {key: os.environ.get(key) for key in before} == before


@pytest.mark.parametrize("scenario", ["S1", "S2", "S3"])
def test_short_config_and_real_base_env_stub_stop_at_ten_steps_without_reset(datasets, scenario):
    dataset = datasets[scenario]
    manager = ReplayScenarioManager(dataset)
    overwrite = replay_smoke.smoke_overwrite(dataset, manager)
    assert overwrite["settings"]["episode_duration"] == 1800
    assert overwrite["settings"]["environment"]["episode_duration"] == 1800
    assert overwrite["settings"]["environment"]["scenario_manager"] is manager
    env = NonphysicalEnvironment(manager)
    env.episode_duration = 1800
    env.n_episode_steps = 10
    env.reset(seed=123)
    for step in range(10):
        _, _, terminated, truncated, _ = env.step(np.array([0], dtype=np.float32))
        assert not terminated
        assert truncated == (step == 9)
    assert env.resets == 1
    assert env.n_steps == 10
    assert len(env.state_log) == 11
    assert [time for time, _ in env.applied] == list(range(0, 1800, 180))
    assert manager.scenarios.index[10] == dataset.start + pd.Timedelta(seconds=1800)


def test_persistence_read_is_historical_not_future_and_preserves_signed_values(datasets, monkeypatch):
    dataset = datasets["S1"]
    signal = "inner_capillary_tube_mats_thermal_load"
    source = SimulationScenarioDataSource.from_scenario_file(
        str(dataset.path), sheet_name="ICTM", historical_signal_ids=[signal]
    )
    reads = []
    original = source.historical_observations

    def history(request):
        reads.append(request)
        assert request.end_time_s <= request.as_of_time_s
        return original(request)

    monkeypatch.setattr(source, "historical_observations", history)
    provider = PersistenceForecastProvider(source, source_cadence_s=60, sign_convention="negative_for_consumption")
    result = provider.predict(DemandForecastRequest("ICTM", signal, 60, 900, 0))
    assert result.point_kw == pytest.approx(-39.00372314453125)
    assert result.information_cutoff_s == 0 < result.issued_at_s
    assert len(reads) == 1
    assert reads[0].start_time_s == 0
    assert reads[0].end_time_s == 60


def test_exception_restores_temporary_configuration(datasets, monkeypatch):
    real = replay_smoke.EtaCtrl
    agents_paths = []

    def fail_after_preparation(*args, **kwargs):
        path = Path(os.environ["MBC_AGENTS_CONFIG_PATH"])
        assert path.exists()
        agents_paths.append(path)
        agents_paths.append(Path(kwargs["config_overwrite"]["paths"]["state_file_relpath"]))
        raise ValueError("injected short-config error")

    monkeypatch.setattr(replay_smoke, "EtaCtrl", fail_after_preparation)
    monkeypatch.setattr(replay_smoke, "load_replay_dataset", lambda *args, **kwargs: datasets["S1"])
    before = {key: os.environ.get(key) for key in ENV_KEYS}
    with pytest.raises(ValueError, match="injected short-config error"):
        replay_smoke.inspect_smoke("S1")
    assert all(not path.exists() for path in agents_paths)
    assert {key: os.environ.get(key) for key in before} == before
    assert real is not replay_smoke.EtaCtrl


def test_no_fallback_when_selected_bundle_is_missing(tmp_path):
    with pytest.raises((ValueError, FileNotFoundError)):
        replay_smoke.inspect_smoke("S1", bundle_dir=tmp_path / "missing")


def test_cli_requested_execution_saves_unique_blocked_receipts_not_episode(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(replay_smoke, "OUTPUT_ROOT", tmp_path)
    monkeypatch.setattr(
        replay_smoke, "inspect_smoke", lambda *args, **kwargs: {"status": "BLOCKED", "simulation_executed": False}
    )
    assert replay_smoke.main(["--scenario", "S1", "--verbose-json"]) == 0
    assert not list(tmp_path.iterdir())
    assert json.loads(capsys.readouterr().out)["dry_run"] is True
    for _ in range(2):
        assert replay_smoke.main(["--scenario", "S1", "--run-local-fmu", "--verbose-json"]) == 2
        report = json.loads(capsys.readouterr().out)
        assert report["status"] == "BLOCKED"
        assert not report["simulation_executed"]
        assert Path(report["report_path"]).is_file()
    assert len(list(tmp_path.rglob("preflight.json"))) == 2
    assert not list(tmp_path.rglob("*episode*"))


def test_cli_validation_error_is_blocked_not_physical_failure(monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise ValueError("invalid source provenance")

    monkeypatch.setattr(replay_smoke, "inspect_smoke", fail)
    assert replay_smoke.main(["--scenario", "S2", "--verbose-json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "BLOCKED"
    assert "invalid source provenance" in report["blockers"][0]
    assert report["completed_controller_steps"] == report["simulated_duration_s"] == 0


def test_execution_requires_both_preflights_to_pass(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(replay_smoke, "OUTPUT_ROOT", tmp_path)
    inspected = []

    def inspect(scenario, **kwargs):
        inspected.append(scenario)
        return {"status": "READY" if scenario == "S1" else "BLOCKED", "simulation_executed": False}

    monkeypatch.setattr(replay_smoke, "inspect_smoke", inspect)
    assert (
        replay_smoke.main(
            ["--scenario", "S1", "--run-local-fmu", "--acknowledge-assumed-price-schedule", "--verbose-json"]
        )
        == 2
    )
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "BLOCKED"
    assert inspected == ["S1", "S2"]
    assert not report["simulation_executed"]
