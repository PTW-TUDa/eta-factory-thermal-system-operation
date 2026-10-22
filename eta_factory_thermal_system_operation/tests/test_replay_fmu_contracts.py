"""Pinned-archive and replay-boundary tests. Native initialization/reset/step are forbidden."""

from __future__ import annotations

import copy
import hashlib
import subprocess
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs import SimEnv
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
    replay_week as week,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    BASELINE_MBC_ACTIONS,
    MBCComponentActionAdapter,
)

ROOT = Path(__file__).resolve().parents[2]
FMU_PATH = "eta_factory_thermal_system_operation/eta_heating_networks/environment/eta_heating_networks.fmu"


@pytest.fixture(autouse=True)
def no_native_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Contract tests must not initialize, reset, load or step a native FMU")

    for cls, names in (
        (SimEnv, ("__init__", "_init_simulator", "reset", "step")),
        (FMUSimulator, ("__init__", "reset", "step")),
        (FMU2Slave, ("__init__", "instantiate", "reset", "doStep")),
        (EtaCtrl, ("play", "prepare_model", "_prepare_environments")),
    ):
        for name in names:
            monkeypatch.setattr(cls, name, forbidden)


@pytest.fixture(scope="module")
def archives():
    return {
        contracts.LEGACY_ID: subprocess.run(
            ["git", "show", f"077820b:{FMU_PATH}"], cwd=ROOT, check=True, capture_output=True
        ).stdout,
        contracts.CORRECTED_ID: subprocess.run(
            ["git", "show", f"09e930d:{FMU_PATH}"], cwd=ROOT, check=True, capture_output=True
        ).stdout,
    }


@pytest.fixture(params=[contracts.LEGACY_ID, contracts.CORRECTED_ID])
def bound_case(request, monkeypatch, archives):
    contract_id = request.param
    monkeypatch.setenv(MODE, str(int(contracts.CONTRACTS[contract_id].python_scaling)))
    content = [archives[contract_id]]
    original_read = Path.read_bytes

    def read(path):
        return content[0] if path.resolve() == LEGACY_PATH.resolve() else original_read(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    original_hash = execution.builder.sha256

    def file_hash(path):
        if Path(path).resolve() == LEGACY_PATH.resolve():
            return hashlib.sha256(content[0]).hexdigest()
        return original_hash(path)

    # Streaming file-hash users must see the same in-memory archive as read_bytes users.
    monkeypatch.setattr(execution.builder, "sha256", file_hash)
    env = object.__new__(HeatingNetworks)
    env.path_fmu = LEGACY_PATH
    # This replaces the instance method, never the forbidden native implementation.
    env._init_simulator = Mock(return_value=None)
    source = {
        "fHeatFlowRate_UnderfloorHeating": -5.470227241516113,
        "fHeatFlowRate_InnerCapillaryTubeMats": -39.00372314453125,
        "fHeatFlowRate_StaticHeating": -2.0,
        "fHeatFlowRate_Compressor": 3.0,
        "T_ambient": 12.0,
        "bProductionModeActivated": True,
        contracts.HP1_SETPOINT: 65.0,
    }
    monkeypatch.setattr(SimEnv, "get_external_inputs", lambda self: dict(source))
    report = {"execution_provenance": {"units": {"model_contract_id": contract_id}}}
    return contract_id, env, report, content, source


def test_both_real_archives_have_explicit_units_and_hp1_contract(bound_case):
    contract_id, env, _report, _content, _source = bound_case
    units = execution.corrected_units(env.path_fmu, contract_id=contract_id)
    contract = contracts.CONTRACTS[contract_id]
    assert units["model_contract_id"] == contract_id
    assert units["fmu_sha256"] == contract.sha256
    assert units["input_factors"] == dict.fromkeys(contracts.THERMAL_INPUTS, 1000.0 if contract.python_scaling else 1.0)
    assert units["source_input_unit"] == "kW"
    assert units["physical_consumer_input_unit"] == "W"
    assert units["hp1"]["on"] == 65.0
    assert units["hp1"]["off"] == 0.0
    assert units["hp1"]["runtime_verified"] == contract.python_scaling
    assert units["license_required_by_metadata"] != contract.python_scaling
    assert units["license_availability"] == "NOT VERIFIED"
    env._init_simulator.assert_not_called()


def test_runtime_assembly_is_existing_path_without_double_scaling(bound_case):
    contract_id, env, report, _content, source = bound_case
    before = dict(source)
    native = env._init_simulator
    with execution.track_effective_inputs(env, report):
        env._init_simulator({})
        first, second = env.get_external_inputs(), env.get_external_inputs()
    factor = 1000.0 if contracts.CONTRACTS[contract_id].python_scaling else 1.0
    assert first == second
    assert first is not second
    assert source == before
    for name in source:
        expected = source[name] * factor if name in contracts.THERMAL_INPUTS else source[name]
        assert first[name] == expected
    assert native.call_count == 1  # A pure mock, never FMUSimulator.
    assert report["execution_provenance"]["units"]["runtime_assembly_calls"] == 2
    assert report["execution_provenance"]["units"]["first_hp1_fmi_setpoint"] == 65.0


@pytest.mark.parametrize("value", [-2.0, 0.0, 2.0])
def test_signed_and_zero_inputs_keep_their_sign(bound_case, value):
    contract_id, env, report, _content, source = bound_case
    source.update(dict.fromkeys(contracts.THERMAL_INPUTS, value))
    with execution.track_effective_inputs(env, report):
        values = env.get_external_inputs()
    factor = 1000.0 if contracts.CONTRACTS[contract_id].python_scaling else 1.0
    assert [values[name] for name in contracts.THERMAL_INPUTS] == [value * factor, value * factor]


@pytest.mark.parametrize(("on", "expected"), [(0.0, 0.0), (1.0, 65.0)])
def test_actual_hp1_adapter_keeps_celsius_numeric_on_and_off(bound_case, on, expected):
    _contract_id, _env, _report, _content, _source = bound_case
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    values = adapter.adapt({"HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm": on}, {})
    index = BASELINE_MBC_ACTIONS.index("HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm")
    assert values[index] == expected


def test_wrong_scaling_rejected_before_init_or_reset(bound_case, monkeypatch):
    contract_id, env, report, _content, _source = bound_case
    monkeypatch.setenv(MODE, str(int(not contracts.CONTRACTS[contract_id].python_scaling)))
    native = env._init_simulator
    with (
        pytest.raises(ValueError, match=r"requires|uncorrected execution forbidden"),
        execution.track_effective_inputs(env, report),
    ):
        env._init_simulator()
    native.assert_not_called()


def test_model_replaced_after_preflight_and_after_first_initialization(bound_case):
    _contract_id, env, report, content, _source = bound_case
    native = env._init_simulator
    with execution.track_effective_inputs(env, report):
        env._init_simulator()
        content[0] = b"replaced after a valid preflight and initialization"
        with pytest.raises(ValueError, match="SHA256"):
            env._init_simulator()  # Would reset a native instance without the final guard.
    assert native.call_count == 1


def test_replacement_between_context_entry_and_first_initialization_is_rejected(bound_case):
    _contract_id, env, report, content, _source = bound_case
    native = env._init_simulator
    with execution.track_effective_inputs(env, report):
        content[0] = b"replaced immediately before the first initialization"
        with pytest.raises(ValueError, match="SHA256"):
            env._init_simulator()
    native.assert_not_called()


def test_path_replaced_after_context_entry_rejected_before_native_call(bound_case, tmp_path):
    _contract_id, env, report, _content, _source = bound_case
    native = env._init_simulator
    with execution.track_effective_inputs(env, report):
        env.path_fmu = tmp_path / "eta_heating_networks.fmu"
        with pytest.raises(ValueError, match="unexpected simulator FMU path"):
            env._init_simulator()
    native.assert_not_called()


@pytest.mark.parametrize("mode", ["", "true", "2", " 1", "1 "])
def test_invalid_environment_values_never_reach_native_init(bound_case, monkeypatch, mode):
    _contract_id, env, report, _content, _source = bound_case
    monkeypatch.setenv(MODE, mode)
    with pytest.raises(ValueError, match="must be 0 or 1"), execution.track_effective_inputs(env, report):
        pytest.fail("Invalid environment value accepted")
    env._init_simulator.assert_not_called()


def test_unknown_hash_rejected_even_with_forged_ready_receipt(bound_case, tmp_path):
    _contract_id, env, report, content, _source = bound_case
    content[0] = b"unknown FMU"
    report["status"] = "READY"
    with pytest.raises(ValueError, match="SHA256"):
        execution.validate_smoke_request(report, tmp_path, acknowledge_assumed_schedule=True)
    env._init_simulator.assert_not_called()


def test_model_changed_between_preflight_and_tracking_is_rejected(bound_case):
    contract_id, env, report, content, _source = bound_case
    report["execution_provenance"]["units"] = execution.corrected_units(env.path_fmu, contract_id=contract_id)
    content[0] = b"different bytes after preflight"
    with pytest.raises(ValueError, match="SHA256"), execution.track_effective_inputs(env, report):
        pytest.fail("Stale receipt accepted")
    env._init_simulator.assert_not_called()


def test_midrun_mode_change_rejected(bound_case, monkeypatch):
    contract_id, env, report, _content, _source = bound_case
    with execution.track_effective_inputs(env, report):
        env.get_external_inputs()
        monkeypatch.setenv(MODE, str(int(not contracts.CONTRACTS[contract_id].python_scaling)))
        with pytest.raises(ValueError, match=r"requires|remain active"):
            env.get_external_inputs()


@pytest.mark.parametrize("value", [None, True, "5", float("nan"), float("inf")])
def test_invalid_assembled_values_rejected(bound_case, value):
    _contract_id, env, report, _content, source = bound_case
    source[contracts.THERMAL_INPUTS[0]] = value
    with execution.track_effective_inputs(env, report), pytest.raises((ValueError, TypeError), match="thermal input"):
        env.get_external_inputs()


def test_missing_assembled_value_rejected(bound_case):
    _contract_id, env, report, _content, source = bound_case
    del source[contracts.THERMAL_INPUTS[0]]
    with (
        execution.track_effective_inputs(env, report),
        pytest.raises((ValueError, RuntimeError), match="input missing"),
    ):
        env.get_external_inputs()


def test_internal_gain_override_rejected_before_initialization(bound_case):
    _contract_id, env, report, _content, _source = bound_case
    native = env._init_simulator
    with execution.track_effective_inputs(env, report), pytest.raises(ValueError, match="gain override"):
        env._init_simulator({"HNLT_CN.kW_to_W.k": 1.0})
    native.assert_not_called()


def test_kelvin_numeric_initial_hp1_override_rejected(bound_case):
    _contract_id, env, report, _content, _source = bound_case
    native = env._init_simulator
    with execution.track_effective_inputs(env, report), pytest.raises(ValueError, match="HP1 numeric"):
        env._init_simulator({contracts.HP1_SETPOINT: 338.15})
    native.assert_not_called()


def test_unknown_contract_rejected(monkeypatch):
    monkeypatch.setenv(MODE, "0")
    with pytest.raises(ValueError, match="Unknown FMU contract"):
        contracts.inspect_fmu_bytes(b"not loaded", "unknown")


def test_corrected_interface_checks_internal_gain_and_hp1_without_native_code(archives, monkeypatch):
    monkeypatch.setenv(MODE, "0")
    with ZipFile(BytesIO(archives[contracts.CORRECTED_ID])) as archive:
        root = ET.fromstring(archive.read("modelDescription.xml"))
    variables = {v.get("name"): v for v in root.findall("./ModelVariables/ScalarVariable")}
    for variable, attribute, value in [
        ("HNLT_CN.kW_to_W.k", "start", "1"),
        (contracts.HP1_SETPOINT, "unit", "K"),
        ("HNHT_HNLT.HeatPump1System.fSetPointAutomatic", "start", "338.15"),
    ]:
        changed = copy.deepcopy(variables)
        changed[variable].find("Real").set(attribute, value)
        with pytest.raises(ValueError, match=r"gain|HP1"):
            contracts._verify_interface(changed, contracts.CONTRACTS[contracts.CORRECTED_ID])


def test_old_receipts_keep_strict_legacy_default_without_rewriting_them(bound_case):
    _contract_id, _env, _report, _content, _source = bound_case
    old = {"status": "READY", "execution_provenance": {"units": {"hp1": {"on": 65.0}}}}
    before = copy.deepcopy(old)
    assert execution.report_contract_id(old) == contracts.LEGACY_ID
    assert old == before


def test_smoke_cli_requires_explicit_corrected_selection():
    assert smoke.parse_args(["--scenario", "S1"]).fmu_contract == contracts.LEGACY_ID
    assert (
        smoke.parse_args(["--scenario", "S1", "--fmu-contract", contracts.CORRECTED_ID]).fmu_contract
        == contracts.CORRECTED_ID
    )


def test_week_cli_passes_explicit_contract_without_execution(monkeypatch):
    inspect = Mock(return_value={"status": "READY"})
    monkeypatch.setattr(week, "inspect_week", inspect)
    assert week.main(["--fmu-contract", contracts.CORRECTED_ID, "--verbose-json"]) == 0
    inspect.assert_called_once_with("S1", "ORIGINAL", fmu_contract=contracts.CORRECTED_ID)


def test_real_preflight_preserves_frozen_manifest_and_records_selected_model(bound_case):
    contract_id, env, _report, _content, _source = bound_case
    manifest = (
        ROOT / "eta_factory_thermal_system_operation/eta_heating_networks/data/scenario_manifests/revision-a-v1.json"
    )
    before = manifest.read_bytes()
    report = smoke.inspect_smoke("S1", fmu_contract=contract_id)
    assert report["status"] == "READY"
    assert not report["simulation_executed"]
    assert report["fmu_sha256"] == contracts.CONTRACTS[contract_id].sha256
    assert report["frozen_references"]["fmu_sha256"] == contracts.CONTRACTS[contracts.LEGACY_ID].sha256
    assert report["execution_provenance"]["units"]["model_contract_id"] == contract_id
    assert manifest.read_bytes() == before
    env._init_simulator.assert_not_called()
