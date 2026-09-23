from __future__ import annotations

import numpy as np
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    BASELINE_MBC_ACTIONS,
    MBCActionMap,
    MBCComponentActionAdapter,
)


def _as_dict(values: np.ndarray) -> dict[str, float]:
    return dict(zip(BASELINE_MBC_ACTIONS, values, strict=True))


def test_mbc_action_map_accepts_only_confirmed_baseline_actions() -> None:
    action_map = MBCActionMap(list(BASELINE_MBC_ACTIONS))
    values = np.zeros(len(BASELINE_MBC_ACTIONS), dtype=np.float64)

    np.testing.assert_array_equal(action_map.map_action(values), values)

    with pytest.raises(ValueError, match="confirmed interface"):
        MBCActionMap([*BASELINE_MBC_ACTIONS, "bAlgorithmPermission"])


def test_hnht_producers_use_mode_specific_temperature_setpoints() -> None:
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    raw = {
        "HNHT_CHP1System_control_bSetStatusOnAlgorithm": 1.0,
        "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm": 12.5,
        "HNHT_CHP2System_control_bSetStatusOnAlgorithm": 1.0,
        "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm": 0.0,
    }

    heating = _as_dict(adapter.adapt(raw, {"bProductionModeActivated": 0.0}))
    production = _as_dict(adapter.adapt(raw, {"bProductionModeActivated": 1.0}))

    assert heating["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] == 59.0
    assert production["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] == 74.0
    assert heating["HNHT_CHP2System_setSetPoint_fSetPointAlgorithm"] == 59.0
    assert heating["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] == 0.0


def test_storage_loading_actions_are_copied_only_while_active() -> None:
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    raw = {
        "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm": 1.0,
        "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm": 0.0,
        "HNLT_HVFASystem_control_bSetStatusOnAlgorithm": 1.0,
        "HNLT_HVFASystem_localSetParameters_bLoadingAlgorithm": 1.0,
    }

    mapped = _as_dict(adapter.adapt(raw, {}))

    assert mapped["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] == 1.0
    assert mapped["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] == 0.0
    assert mapped["HNLT_HVFASystem_control_bSetStatusOnAlgorithm"] == 1.0
    assert mapped["HNLT_HVFASystem_localSetParameters_bLoadingAlgorithm"] == 1.0


def test_octm_buy_operation_uses_physical_cooling_setpoint() -> None:
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    raw = {
        "HNLT_OuterCapillaryTubeMats_control_bSetStatusOnAlgorithm": 1.0,
        # Cleared thermal power is deliberately not interpreted as a temperature.
        "HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm": 125.0,
    }

    heating = _as_dict(adapter.adapt(raw, {"bProductionModeActivated": 0.0}))
    production = _as_dict(adapter.adapt(raw, {"bProductionModeActivated": 1.0}))

    assert heating["HNLT_OuterCapillaryTubeMats_control_bSetStatusOnAlgorithm"] == 1.0
    assert heating["HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm"] == 40.0
    assert production["HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm"] == 34.0
    assert "bAlgorithmPermission" not in heating
