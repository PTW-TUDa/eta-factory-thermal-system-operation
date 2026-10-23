"""External corrected-model selection through the existing smoke runner; never executes an FMU."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest.mock import Mock

import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs import SimEnv, sim_env
from eta_ctrl.simulators import FMUSimulator
from fmpy.fmi2 import FMU2Slave

from eta_factory_thermal_system_operation.eta_heating_networks.environment import fmu_contracts as contracts
from eta_factory_thermal_system_operation.eta_heating_networks.environment.eta_heating_networks_sim import (
    HeatingNetworks,
)
from eta_factory_thermal_system_operation.eta_heating_networks.environment.legacy_unit_adapter import LEGACY_PATH, MODE
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (
    replay_execution as execution,
    replay_smoke as smoke,
    replay_smoke_runtime as runtime,
)

ROOT = Path(__file__).resolve().parents[2]
FMU_FILE = "eta_factory_thermal_system_operation/eta_heating_networks/environment/eta_heating_networks.fmu"
PYTHON_SIMULATOR_INIT = SimEnv._init_simulator


@pytest.fixture(autouse=True)
def no_native_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Smoke-selection tests must not construct, initialize, reset or step a native FMU")

    for cls, names in (
        (SimEnv, ("__init__", "_init_simulator", "reset", "step")),
        (FMUSimulator, ("__init__", "reset", "step")),
        (FMU2Slave, ("__init__", "instantiate", "reset", "doStep")),
        (EtaCtrl, ("play", "prepare_model", "_prepare_environments")),
    ):
        for name in names:
            monkeypatch.setattr(cls, name, forbidden)
    monkeypatch.setenv(MODE, "0")
    monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)


@pytest.fixture(scope="module")
def corrected_archive():
    return subprocess.run(["git", "show", f"09e930d:{FMU_FILE}"], cwd=ROOT, check=True, capture_output=True).stdout


@pytest.fixture
def model_case(tmp_path, corrected_archive, monkeypatch):
    path = tmp_path / "corrected.fmu"
    path.write_bytes(corrected_archive)
    report = {
        "status": "READY",
        "execution_provenance": {"units": execution.corrected_units(path, contract_id=contracts.CORRECTED_ID)},
    }
    source = {
        "fHeatFlowRate_UnderfloorHeating": -5.470227241516113,
        "fHeatFlowRate_InnerCapillaryTubeMats": -39.00372314453125,
        "fHeatFlowRate_StaticHeating": -2.0,
        "T_ambient": 12.0,
        contracts.HP1_SETPOINT: 65.0,
    }
    monkeypatch.setattr(SimEnv, "get_external_inputs", lambda self: dict(source))
    env = object.__new__(HeatingNetworks)
    env.path_fmu = LEGACY_PATH
    env._init_simulator = Mock()
    return path, report, source, env


def test_external_file_requires_corrected_contract_and_verified_hash(model_case):
    path, report, _source, env = model_case
    assert contracts.verify_fmu_contract(path, contracts.CORRECTED_ID)["identity_verified"]
    assert report["execution_provenance"]["units"]["fmu_path"] == str(path.resolve())
    with pytest.raises(ValueError, match="requires"):
        contracts.verify_fmu_contract(path)
    path.write_bytes(b"unknown model")
    with pytest.raises(ValueError, match="SHA256"):
        execution.select_smoke_fmu(env, report)
    assert env.path_fmu == LEGACY_PATH
    env._init_simulator.assert_not_called()


def test_legacy_still_rejects_external_path_even_for_matching_bytes(tmp_path, monkeypatch):
    monkeypatch.setenv(MODE, "1")
    path = tmp_path / "legacy.fmu"
    path.write_bytes(LEGACY_PATH.read_bytes())
    with pytest.raises(ValueError, match="unexpected simulator FMU path"):
        contracts.verify_fmu_contract(path)


@pytest.mark.parametrize("mode", ["1", "", "2", "true"])
def test_incompatible_adapter_mode_blocks_selection_before_native_init(model_case, monkeypatch, mode):
    _path, report, _source, env = model_case
    monkeypatch.setenv(MODE, mode)
    with pytest.raises(ValueError, match=r"requires|must be 0 or 1"):
        execution.select_smoke_fmu(env, report)
    env._init_simulator.assert_not_called()


def test_missing_file_blocks_selection_before_native_init(model_case):
    path, report, _source, env = model_case
    path.unlink()  # Only the disposable fixture file, never a repository model.
    with pytest.raises(FileNotFoundError):
        execution.select_smoke_fmu(env, report)
    env._init_simulator.assert_not_called()


def test_existing_simenv_receives_selected_path_without_model_copy_or_extra_scaling(model_case, monkeypatch):
    path, report, source, env = model_case
    before = LEGACY_PATH.read_bytes()
    native_calls = []

    class FakeSimulator:
        def __init__(self, env_id, model_path, **kwargs):
            native_calls.append((env_id, model_path, kwargs))

    # Exercise only ETA-Ctrl's Python path forwarding, with the native constructor replaced entirely.
    monkeypatch.setattr(sim_env, "FMUSimulator", FakeSimulator)
    env.env_id = 1
    env.episode_duration = 1800
    env.sampling_time = 180
    env.sim_steps_per_sample = 1
    env.state_config = SimpleNamespace(ext_inputs=[], ext_outputs=[], map_ext_ids={})
    env._init_simulator = MethodType(PYTHON_SIMULATOR_INIT, env)
    execution.select_smoke_fmu(env, report)
    with execution.track_effective_inputs(env, report):
        assert env.get_external_inputs() == env.get_external_inputs() == source
        env._init_simulator({})
    assert len(native_calls) == 1
    assert native_calls[0][1] == path.resolve()
    assert native_calls[0][2]["stop_time"] == 1800
    assert native_calls[0][2]["step_size"] == 180
    assert LEGACY_PATH.read_bytes() == before


def test_no_model_swap_after_initialization(model_case):
    _path, report, _source, env = model_case
    env.simulator = object()
    with pytest.raises(ValueError, match="must precede"):
        execution.select_smoke_fmu(env, report)
    assert env.path_fmu == LEGACY_PATH


@pytest.mark.parametrize("change", ["before_tracking", "before_init", "before_reset", "wrong_path"])
def test_external_model_or_path_replacement_never_reaches_native_init(model_case, change, tmp_path):
    path, report, _source, env = model_case
    native = env._init_simulator
    execution.select_smoke_fmu(env, report)
    if change == "before_tracking":
        path.write_bytes(b"changed after preflight")
        with pytest.raises(ValueError, match="SHA256"), execution.track_effective_inputs(env, report):
            pytest.fail("Changed file accepted")
    else:
        with execution.track_effective_inputs(env, report):
            if change == "before_reset":
                env._init_simulator({})  # Pure mock only; the second call must not reach it.
            if change == "wrong_path":
                env.path_fmu = tmp_path / "other.fmu"
            else:
                path.write_bytes(b"changed immediately before init/reset")
            with pytest.raises(ValueError, match=r"SHA256|unexpected simulator FMU path"):
                env._init_simulator({})
    assert native.call_count == int(change == "before_reset")


def test_selected_file_is_revalidated_by_runtime_authorization(model_case, tmp_path):
    path, report, _source, env = model_case
    output = tmp_path / "new-result"
    output.mkdir()
    execution.validate_smoke_request(report, output, acknowledge_assumed_schedule=True)
    with pytest.raises(ValueError, match="acknowledgement"):
        execution.validate_smoke_request(report, output, acknowledge_assumed_schedule=False)
    path.write_bytes(b"changed after READY")
    with pytest.raises(ValueError, match="SHA256"):
        runtime.run_local_smoke("S1", output, report, acknowledge_assumed_schedule=True)
    assert not list(output.iterdir())
    env._init_simulator.assert_not_called()


def test_real_corrected_preflight_preserves_legacy_model_and_frozen_short_contract(model_case):
    path, _report, _source, env = model_case
    before = LEGACY_PATH.read_bytes()
    report = smoke.inspect_smoke("S1", fmu_contract=contracts.CORRECTED_ID, fmu_path=path)
    assert report["status"] == "READY"
    assert not report["simulation_executed"]
    assert report["completed_controller_steps"] == report["simulated_duration_s"] == 0
    assert report["step_budget"] == 10
    assert report["requested_duration_s"] == 1800
    assert report["sampling_time_s"] == 180
    assert report["seed"] == 123
    assert report["boiler_dispatch_mode"] == "quantity_temperature"
    assert report["frozen_references"]["fmu_sha256"] == contracts.CONTRACTS[contracts.LEGACY_ID].sha256
    units = report["execution_provenance"]["units"]
    assert units["fmu_path"] == str(path.resolve())
    assert units["model_contract_id"] == contracts.CORRECTED_ID
    assert units["fmu_sha256"] == contracts.CONTRACTS[contracts.CORRECTED_ID].sha256
    assert set(units["input_factors"].values()) == {1.0}
    assert units["hp1"]["on"] == 65.0
    assert units["hp1"]["off"] == 0.0
    assert execution.report_contract_options(report, include_fmu_path=True) == {
        "fmu_contract": contracts.CORRECTED_ID,
        "fmu_path": path.resolve(),
    }
    assert LEGACY_PATH.read_bytes() == before
    env._init_simulator.assert_not_called()


def test_cli_passes_model_path_but_does_not_request_execution_by_default(model_case, monkeypatch, capsys):
    path, report, _source, _env = model_case
    inspect = Mock(return_value=report)
    monkeypatch.setattr(smoke, "inspect_smoke", inspect)
    assert (
        smoke.main(
            ["--scenario", "S1", "--fmu-contract", contracts.CORRECTED_ID, "--fmu-path", str(path), "--verbose-json"]
        )
        == 0
    )
    inspect.assert_called_once_with(
        "S1", bundle_dir=None, first_day_boundary=False, fmu_contract=contracts.CORRECTED_ID, fmu_path=path
    )
    saved = json.loads(capsys.readouterr().out)
    assert saved["dry_run"]
    assert not saved["physical_execution_requested"]


def test_cli_keeps_tariff_authorization_gate_for_corrected_model(model_case, tmp_path, monkeypatch, capsys):
    path, report, _source, _env = model_case
    monkeypatch.setattr(smoke, "OUTPUT_ROOT", tmp_path / "results")
    monkeypatch.setattr(smoke, "inspect_smoke", Mock(return_value=report))
    run = Mock(side_effect=AssertionError("Unapproved runtime called"))
    monkeypatch.setattr(runtime, "run_local_smoke", run)
    assert (
        smoke.main(
            [
                "--scenario",
                "S1",
                "--fmu-contract",
                contracts.CORRECTED_ID,
                "--fmu-path",
                str(path),
                "--run-local-fmu",
                "--verbose-json",
            ]
        )
        == 2
    )
    blocked = json.loads(capsys.readouterr().out)
    assert blocked["status"] == "BLOCKED"
    assert "acknowledgement" in blocked["blockers"][0]
    run.assert_not_called()


def test_cli_preserves_selection_in_both_preflights_and_new_result_directories(
    model_case, tmp_path, monkeypatch, capsys
):
    path, report, _source, _env = model_case
    monkeypatch.setattr(smoke, "OUTPUT_ROOT", tmp_path / "results")
    inspect = Mock(side_effect=lambda *args, **kwargs: dict(report))
    monkeypatch.setattr(smoke, "inspect_smoke", inspect)
    # Only intercept the boundary to execution; no physical run or fabricated physical receipt.
    run = Mock(side_effect=lambda scenario, directory, preflight, **kwargs: preflight)
    monkeypatch.setattr(runtime, "run_local_smoke", run)
    argv = [
        "--scenario",
        "S1",
        "--fmu-contract",
        contracts.CORRECTED_ID,
        "--fmu-path",
        str(path),
        "--run-local-fmu",
        "--acknowledge-assumed-price-schedule",
        "--verbose-json",
    ]
    reports = []
    for _ in range(2):
        assert smoke.main(argv) == 0
        reports.append(json.loads(capsys.readouterr().out))
    assert [call.args[0] for call in inspect.call_args_list] == ["S1", "S2", "S1", "S2"]
    assert all(call.kwargs["fmu_path"] == path for call in inspect.call_args_list)
    assert run.call_count == 2
    assert reports[0]["report_path"] != reports[1]["report_path"]
    for saved in reports:
        units = saved["execution_provenance"]["units"]
        assert units["model_contract_id"] == contracts.CORRECTED_ID
        assert units["fmu_path"] == str(path.resolve())
        assert Path(saved["report_path"]).is_file()
    assert not list((tmp_path / "results").rglob("*episode.csv"))
