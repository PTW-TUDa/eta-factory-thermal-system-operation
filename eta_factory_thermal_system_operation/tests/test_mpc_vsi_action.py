import numpy as np
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.controller.eta_hnht_mpc_agent import (
    WATER_DENSITY_KG_PER_M3,
    WATER_SPECIFIC_HEAT_CAPACITY_KJ_PER_KG_K,
    calculate_vsi_volume_flow_m3_per_h,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import MPCActionMap

VSI_ACTIONS = [
    "HNHT_CHP1System_control_bSetStatusOnAlgorithm",
    "HNHT_CHP1System_CHP_control_bSetStatusOnAlgorithm",
    "HNHT_CHP1System_CHP_setSetPoint_fSetPointAlgorithm",
    "HNHT_CHP2System_control_bSetStatusOnAlgorithm",
    "HNHT_CHP2System_CHP_control_bSetStatusOnAlgorithm",
    "HNHT_CHP2System_CHP_setSetPoint_fSetPointAlgorithm",
    "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm",
    "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm",
    "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm",
    "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm",
    "HNHT_VSIStorageSystem_SV307_control_bSetStatusOnAlgorithm",
    "HNHT_VSIStorageSystem_SV307_setSetPoint_fSetPointAlgorithm",
]


def test_calculate_vsi_volume_flow_preserves_heat_flow_sign() -> None:
    expected = 10.0 * 3600.0 / (20.0 * WATER_SPECIFIC_HEAT_CAPACITY_KJ_PER_KG_K * WATER_DENSITY_KG_PER_M3)

    assert calculate_vsi_volume_flow_m3_per_h(10.0, 60.0, 80.0, 60.0) == pytest.approx(expected)
    assert calculate_vsi_volume_flow_m3_per_h(-10.0, 60.0, 80.0, 60.0) == pytest.approx(-expected)


@pytest.mark.parametrize("hnht_temperature", [69.6, 70.0, 70.4])
def test_calculate_vsi_volume_flow_returns_zero_below_one_kelvin_difference(hnht_temperature: float) -> None:
    assert calculate_vsi_volume_flow_m3_per_h(10.0, 60.0, 80.0, hnht_temperature) == 0.0


def test_calculate_vsi_volume_flow_at_one_kelvin_difference() -> None:
    result = calculate_vsi_volume_flow_m3_per_h(10.0, 60.0, 80.0, 69.0)

    assert result > 0.0


@pytest.mark.parametrize(
    ("volume_flow", "expected_setpoint", "expected_loading", "expected_on"),
    [(0.0, 34.0, 0, 0), (1.0, 46.3, 0, 1), (-1.0, 46.3, 1, 1), (3.0, 87.0, 0, 1)],
)
def test_mpc_action_map_controls_sv307(
    volume_flow: float, expected_setpoint: float, expected_loading: int, expected_on: int
) -> None:
    action_map = MPCActionMap(VSI_ACTIONS)
    action_map.include_sim_only_actions = False

    result = action_map.map_action(np.array([0.0, 0.0, 0.0, volume_flow, 60.0]))

    assert result["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] == expected_on
    assert result["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] == expected_loading
    assert result["HNHT_VSIStorageSystem_SV307_control_bSetStatusOnAlgorithm"] == expected_on
    assert result["HNHT_VSIStorageSystem_SV307_setSetPoint_fSetPointAlgorithm"] == pytest.approx(
        expected_setpoint, abs=0.1
    )
