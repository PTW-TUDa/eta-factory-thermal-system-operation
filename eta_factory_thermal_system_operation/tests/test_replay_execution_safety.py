"""Corrected execution guards and provenance, never native FMU execution."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs import SimEnv
from eta_ctrl.simulators import FMUSimulator
from fmpy.fmi2 import FMU2Slave

from eta_factory_thermal_system_operation.eta_heating_networks.environment import legacy_unit_adapter as legacy
from eta_factory_thermal_system_operation.eta_heating_networks.environment.eta_heating_networks_sim import (
    HeatingNetworks,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (
    replay_execution as execution,
    replay_smoke as smoke,
    replay_smoke_runtime as runtime,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset


@pytest.fixture(autouse=True)
def no_native_execution(monkeypatch):
    def forbidden(*a, **k):
        pytest.fail("Execution safety tests must not create or step a physical FMU")

    for cls, names in (
        (FMUSimulator, ("__init__", "step")),
        (FMU2Slave, ("__init__", "instantiate", "doStep")),
        (SimEnv, ("__init__", "_init_simulator", "step")),
        (EtaCtrl, ("play", "prepare_model", "_prepare_environments")),
    ):
        for name in names:
            monkeypatch.setattr(cls, name, forbidden)
    monkeypatch.setenv(legacy.MODE, "1")
    monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)


@pytest.fixture(scope="module")
def dataset():
    return load_replay_dataset("S1", "ORIGINAL")


@pytest.mark.parametrize("flag", [None, "0", "", "true", "2", " 1"])
def test_preflight_blocks_disabled_or_invalid_flag_before_loading_data(flag, monkeypatch, capsys):
    if flag is None:
        monkeypatch.delenv(legacy.MODE)
    else:
        monkeypatch.setenv(legacy.MODE, flag)
    load = Mock(side_effect=AssertionError("Guard must reject before data preparation"))
    monkeypatch.setattr(smoke, "load_replay_dataset", load)
    assert smoke.main(["--scenario", "S1", "--first-day-boundary", "--verbose-json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "BLOCKED"
    assert legacy.MODE in report["blockers"][0]
    assert not report["simulation_executed"]
    load.assert_not_called()


def test_actual_boundary_preflight_requires_and_records_verified_units(dataset, monkeypatch):
    monkeypatch.setattr(smoke, "load_replay_dataset", lambda *a, **k: dataset)
    report = smoke.inspect_smoke("S1", first_day_boundary=True)
    assert report["status"] == "READY"
    assert report["step_budget"] == 490
    assert report["requested_duration_s"] == 88200
    p = report["execution_provenance"]
    assert p["units"]["flag_value"] == "1"
    assert p["units"]["fmu_sha256"] == legacy.LEGACY_SHA256
    assert p["units"]["hp1"]["on"] == 65.0
    assert p["units"]["hp1"]["off"] == 0.0
    assert p["units"]["runtime_assembly_calls"] == 0
    assert p["provider"] == "persistence"
    assert p["startup_context_id"] == "REVISION-A-PERSISTENCE-STARTUP-v1"
    assert p["git"]["commit"]
    assert isinstance(p["git"]["dirty"], bool)
    assert len(p["git"]["source_change_fingerprint"]) == 64
    assert p["economic_horizon_s"] == 604800
    assert p["market_policy_schema_version"] == 2
    for key in ("dataset_sha256", "source_sha256", "experiment_config_sha256", "effective_state_config_sha256"):
        assert len(p[key]) == 64
    assert not report["simulation_executed"]


def test_changed_fmu_hash_blocks_the_real_preflight(monkeypatch, capsys):
    monkeypatch.setattr(legacy, "LEGACY_SHA256", "0" * 64)
    assert smoke.main(["--scenario", "S1", "--verbose-json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "BLOCKED"
    assert "SHA256=" in report["blockers"][0]


def test_unexpected_fmu_path_is_not_a_compatible_new_model(tmp_path):
    with pytest.raises(ValueError, match="unexpected simulator FMU path"):
        execution.corrected_units(tmp_path / "eta_heating_networks.fmu")


def test_forged_ready_receipt_cannot_bypass_runner_guard(tmp_path, monkeypatch):
    monkeypatch.setenv(legacy.MODE, "0")
    with pytest.raises(ValueError, match="uncorrected execution forbidden"):
        runtime.run_local_smoke("S1", tmp_path, {"status": "READY"}, acknowledge_assumed_schedule=True)
    assert not list(tmp_path.iterdir())


def test_guard_precedes_actual_reset_even_after_preflight(monkeypatch, tmp_path):
    env = SimpleNamespace(path_fmu=legacy.LEGACY_PATH, reset=Mock())
    monkeypatch.setenv(legacy.MODE, "0")
    with pytest.raises(ValueError, match="uncorrected execution forbidden"):
        runtime.execute_tracked(env, None, None, {"execution_provenance": {}}, tmp_path, False)
    env.reset.assert_not_called()


def test_old_output_directory_is_rejected_without_overwrite(tmp_path):
    evidence = tmp_path / "startup_context_kw.csv"
    evidence.write_bytes(b"preserve historical evidence")
    with pytest.raises(ValueError, match="historical results must never be overwritten"):
        runtime.run_local_smoke("S1", tmp_path, {"status": "READY"}, acknowledge_assumed_schedule=True)
    assert evidence.read_bytes() == b"preserve historical evidence"
    assert list(tmp_path.iterdir()) == [evidence]


def test_runtime_requires_tariff_acknowledgement_before_any_output(tmp_path):
    with pytest.raises(ValueError, match="acknowledgement"):
        runtime.run_local_smoke("S1", tmp_path, {"status": "READY"})
    assert not list(tmp_path.iterdir())


def test_runtime_observer_does_not_double_scale_and_rejects_midrun_disable(monkeypatch):
    source = dict(zip(legacy.THERMAL_INPUTS, [-2.0, 3.0], strict=True))
    monkeypatch.setattr(SimEnv, "get_external_inputs", lambda self: dict(source))
    env = object.__new__(HeatingNetworks)
    env.path_fmu = legacy.LEGACY_PATH
    report = {"execution_provenance": {}}
    with execution.track_effective_inputs(env, report):
        assert env.get_external_inputs() == dict(zip(legacy.THERMAL_INPUTS, [-2000.0, 3000.0], strict=True))
        assert env.get_external_inputs() == dict(zip(legacy.THERMAL_INPUTS, [-2000.0, 3000.0], strict=True))
        monkeypatch.setenv(legacy.MODE, "0")
        with pytest.raises(ValueError, match="remain active"):
            env.get_external_inputs()
    units = report["execution_provenance"]["units"]
    assert units["runtime_assembly_calls"] == 2
    assert units["first_effective_fmi_inputs"][legacy.THERMAL_INPUTS[0]] == -2000.0
    assert source[legacy.THERMAL_INPUTS[0]] == -2.0


def test_dirty_fingerprint_covers_untracked_source_bytes(tmp_path, monkeypatch):
    module = tmp_path / "untracked.py"
    module.write_text("one", encoding="utf-8")
    monkeypatch.setattr(execution, "ROOT", tmp_path)

    def git(args, **kwargs):
        command = args[1:]
        values = {
            ("status", "--porcelain=v1"): b"?? untracked.py\n",
            ("diff", "--binary", "HEAD", "--"): b"",
            ("ls-files", "--others", "--exclude-standard", "-z"): b"untracked.py\0",
            ("rev-parse", "HEAD"): b"a" * 40,
            ("branch", "--show-current"): b"test-stub",
        }
        return SimpleNamespace(stdout=values[tuple(command)])

    monkeypatch.setattr(execution.subprocess, "run", git)
    before = execution.git_identity(executor=module)
    module.write_text("two", encoding="utf-8")
    after = execution.git_identity(executor=module)
    assert before["dirty"]
    assert not before["full_source_fingerprint_available"]
    assert before["source_change_fingerprint"] != after["source_change_fingerprint"]
    assert before["untracked_sha256"] != after["untracked_sha256"]
