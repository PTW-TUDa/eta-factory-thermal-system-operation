"""Isolated legacy-unit adapter regressions; no native FMU, data or environment initialization."""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from eta_ctrl.envs import SimEnv
from eta_ctrl.simulators import FMUSimulator
from fmpy.fmi2 import FMU2Slave

from eta_factory_thermal_system_operation.eta_heating_networks.environment import eta_heating_networks_sim as simulation

MODE = "MAS_LEGACY_UFH_ICTM_X1000"
LEGACY_SHA256 = "916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84"
THERMAL_INPUTS = ("fHeatFlowRate_UnderfloorHeating", "fHeatFlowRate_InnerCapillaryTubeMats")


@pytest.fixture
def adapter(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Adapter unit tests must not initialize or simulate an FMU")

    for cls, methods in (
        (SimEnv, ("__init__", "_init_simulator", "simulate", "step")),
        (FMUSimulator, ("__init__", "step")),
        (FMU2Slave, ("__init__", "instantiate", "doStep")),
    ):
        for method in methods:
            monkeypatch.setattr(cls, method, forbidden)

    source = {
        "fHeatFlowRate_UnderfloorHeating": -5.470227241516113,
        "fHeatFlowRate_InnerCapillaryTubeMats": -39.00372314453125,
        "fHeatFlowRate_StaticHeating": -1.25,
        "fHeatFlowRate_CentralMachineHeatingHNHT": -2.5,
        "fHeatFlowRate_CentralMachineSupplyHNLT": 3.75,
        "fHeatFlowRate_Compressor": 4.0,
        "T_ambient": 12.0,
        "bProductionModeActivated": True,
    }
    assembled = []

    def parent_inputs(self):
        values = dict(source)
        assembled.append(values)
        return values

    monkeypatch.setattr(SimEnv, "get_external_inputs", parent_inputs)
    monkeypatch.delenv(MODE, raising=False)
    environment = object.__new__(simulation.HeatingNetworks)
    environment.path_fmu = Path(simulation.__file__).resolve().with_name("eta_heating_networks.fmu")
    read_bytes = Mock(return_value=b"mock legacy FMU bytes; never loaded")
    digest = Mock(return_value=SimpleNamespace(hexdigest=lambda: LEGACY_SHA256))
    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    monkeypatch.setattr(hashlib, "sha256", digest)
    return SimpleNamespace(env=environment, source=source, assembled=assembled, read=read_bytes, digest=digest)


@pytest.mark.parametrize("mode", [None, "0"])
def test_disabled_adapter_preserves_inputs_without_accessing_fmu(adapter, monkeypatch, mode):
    if mode is not None:
        monkeypatch.setenv(MODE, mode)
    expected = dict(adapter.source)
    result = adapter.env.get_external_inputs()
    assert result == expected
    assert adapter.source == expected
    adapter.read.assert_not_called()
    adapter.digest.assert_not_called()


def test_enabled_adapter_scales_only_ufh_and_ictm_initial_values(adapter, monkeypatch):
    monkeypatch.setenv(MODE, "1")
    expected = dict(adapter.source)
    expected.update(
        fHeatFlowRate_UnderfloorHeating=-5470.227241516113,
        fHeatFlowRate_InnerCapillaryTubeMats=-39003.72314453125,
    )
    result = adapter.env.get_external_inputs()
    assert result == expected
    adapter.read.assert_called_once_with()
    adapter.digest.assert_called_once_with(b"mock legacy FMU bytes; never loaded")


@pytest.mark.parametrize(("value", "expected"), [(-2, -2000.0), (0, 0.0), (2, 2000.0), (-0.125, -125.0)])
def test_enabled_adapter_preserves_sign_for_both_thermal_inputs(adapter, monkeypatch, value, expected):
    monkeypatch.setenv(MODE, "1")
    adapter.source.update(dict.fromkeys(THERMAL_INPUTS, value))
    result = adapter.env.get_external_inputs()
    assert [result[name] for name in THERMAL_INPUTS] == [expected, expected]


@pytest.mark.parametrize("mode", ["", "true", "True", "2", "-1", " 1", "1 "])
def test_invalid_environment_value_is_rejected(adapter, monkeypatch, mode):
    monkeypatch.setenv(MODE, mode)
    with pytest.raises(ValueError, match="MAS_LEGACY_UFH_ICTM_X1000 must be 0 or 1"):
        adapter.env.get_external_inputs()
    adapter.read.assert_not_called()


def test_wrong_fmu_path_is_rejected_before_hashing(adapter, monkeypatch, tmp_path):
    monkeypatch.setenv(MODE, "1")
    adapter.env.path_fmu = tmp_path / "eta_heating_networks.fmu"
    with pytest.raises(RuntimeError, match="unexpected simulator FMU path"):
        adapter.env.get_external_inputs()
    adapter.read.assert_not_called()
    adapter.digest.assert_not_called()


def test_wrong_fmu_hash_is_rejected_without_marking_verified(adapter, monkeypatch):
    monkeypatch.setenv(MODE, "1")
    adapter.digest.return_value = SimpleNamespace(hexdigest=lambda: "0" * 64)
    with pytest.raises(RuntimeError, match="forbidden for this FMU: SHA256=" + "0" * 64):
        adapter.env.get_external_inputs()
    assert not getattr(adapter.env, "_legacy_fmu_hash_verified", False)


@pytest.mark.parametrize("name", THERMAL_INPUTS)
def test_missing_thermal_input_is_rejected(adapter, monkeypatch, name):
    monkeypatch.setenv(MODE, "1")
    del adapter.source[name]
    with pytest.raises(RuntimeError, match="Required FMU input missing: " + name):
        adapter.env.get_external_inputs()


@pytest.mark.parametrize("name", THERMAL_INPUTS)
@pytest.mark.parametrize("value", [True, False, None, "1.0", [], {}])
def test_non_numeric_thermal_input_is_rejected(adapter, monkeypatch, name, value):
    monkeypatch.setenv(MODE, "1")
    adapter.source[name] = value
    with pytest.raises(TypeError, match="Non-numeric thermal input: " + name):
        adapter.env.get_external_inputs()


@pytest.mark.parametrize("name", THERMAL_INPUTS)
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_thermal_input_is_rejected(adapter, monkeypatch, name, value):
    monkeypatch.setenv(MODE, "1")
    adapter.source[name] = value
    with pytest.raises(ValueError, match="Non-finite thermal input: " + name):
        adapter.env.get_external_inputs()


def test_repeated_calls_do_not_scale_cumulatively_or_mutate_source(adapter, monkeypatch):
    monkeypatch.setenv(MODE, "1")
    original = dict(adapter.source)
    first = adapter.env.get_external_inputs()
    second = adapter.env.get_external_inputs()
    assert first == second
    assert first is not second
    assert adapter.assembled[0] is not adapter.assembled[1]
    assert second[THERMAL_INPUTS[0]] == -5470.227241516113
    assert second[THERMAL_INPUTS[1]] == -39003.72314453125
    assert adapter.source == original
    adapter.read.assert_called_once_with()
    adapter.digest.assert_called_once()

    monkeypatch.setenv(MODE, "0")
    assert adapter.env.get_external_inputs() == original
