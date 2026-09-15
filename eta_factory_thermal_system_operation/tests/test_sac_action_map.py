from __future__ import annotations

import numpy as np
import pytest
from gymnasium import spaces

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    DRLAgentContinuousActionMap,
)

STATE_ACTIONS = [
    "HNHT_CHP1System_control_bSetStatusOnAlgorithm",
    "HNHT_CHP1System_RV32x_control_bSetStatusOnAlgorithm",
    "HNHT_CHP1System_RV32x_localSetParameters_nControlModeAlgorithm",
    "HNHT_CHP1System_RV32x_setSetPoint_fSetPointAlgorithm",
    "HNHT_CHP1System_CHP_control_bSetStatusOnAlgorithm",
    "HNHT_CHP1System_CHP_localSetParameters_nControlModeAlgorithm",
    "HNHT_CHP1System_CHP_setSetPoint_fSetPointAlgorithm",
    "HNHT_CHP2System_control_bSetStatusOnAlgorithm",
    "HNHT_CHP2System_RV32x_control_bSetStatusOnAlgorithm",
    "HNHT_CHP2System_RV32x_localSetParameters_nControlModeAlgorithm",
    "HNHT_CHP2System_RV32x_setSetPoint_fSetPointAlgorithm",
    "HNHT_CHP2System_CHP_control_bSetStatusOnAlgorithm",
    "HNHT_CHP2System_CHP_localSetParameters_nControlModeAlgorithm",
    "HNHT_CHP2System_CHP_setSetPoint_fSetPointAlgorithm",
    "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm",
    "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm",
    "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm",
    "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm",
    "HNHT_VSIStorageSystem_setSetPoint_fSetPointAlgorithm",
]


@pytest.fixture
def mapper() -> DRLAgentContinuousActionMap:
    return DRLAgentContinuousActionMap(STATE_ACTIONS)


def mapped_action(mapper: DRLAgentContinuousActionMap, action: list[float]) -> dict[str, float]:
    return dict(zip(STATE_ACTIONS, mapper.map_action(np.asarray(action, dtype=np.float32)), strict=True))


def test_sac_action_space_is_four_dimensional_box(mapper: DRLAgentContinuousActionMap) -> None:
    assert mapper.action_space == spaces.Box(low=-1.0, high=1.0, shape=(4,), dtype=np.float32)


@pytest.mark.parametrize(
    ("action", "expected_on", "expected_set_point"),
    [(-1.0, 0, 0.0), (0.0, 0, 0.0), (0.5, 1, 75.0), (1.0, 1, 100.0)],
)
def test_sac_maps_chp_to_constant_power(
    mapper: DRLAgentContinuousActionMap,
    action: float,
    expected_on: int,
    expected_set_point: float,
) -> None:
    result = mapped_action(mapper, [action, -1.0, -1.0, 0.0])

    assert result["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] == expected_on
    assert result["HNHT_CHP1System_CHP_control_bSetStatusOnAlgorithm"] == expected_on
    assert result["HNHT_CHP1System_CHP_setSetPoint_fSetPointAlgorithm"] == pytest.approx(expected_set_point)
    assert result["HNHT_CHP1System_CHP_localSetParameters_nControlModeAlgorithm"] == 0
    assert result["HNHT_CHP1System_RV32x_control_bSetStatusOnAlgorithm"] == expected_on
    assert result["HNHT_CHP1System_RV32x_localSetParameters_nControlModeAlgorithm"] == 0
    assert result["HNHT_CHP1System_RV32x_setSetPoint_fSetPointAlgorithm"] == 100


def test_sac_keeps_both_rvs_in_position_mode(mapper: DRLAgentContinuousActionMap) -> None:
    result = mapped_action(mapper, [-1.0, 1.0, -1.0, 0.0])

    assert result["HNHT_CHP1System_RV32x_localSetParameters_nControlModeAlgorithm"] == 0
    assert result["HNHT_CHP2System_RV32x_localSetParameters_nControlModeAlgorithm"] == 0


@pytest.mark.parametrize(
    ("action", "expected_on", "expected_temperature"),
    [(-1.0, 0, 0.0), (0.0, 0, 0.0), (0.5, 1, 66.5), (1.0, 1, 74.0)],
)
def test_sac_maps_boiler_to_target_temperature(
    mapper: DRLAgentContinuousActionMap,
    action: float,
    expected_on: int,
    expected_temperature: float,
) -> None:
    result = mapped_action(mapper, [-1.0, -1.0, action, 0.0])

    assert result["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] == expected_on
    assert result["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] == pytest.approx(expected_temperature)


@pytest.mark.parametrize(
    ("action", "expected_on", "expected_loading", "expected_set_point"),
    [
        (-1.0, 1, 0, 100.0),
        (-0.34, 0, 0, 0.0),
        (0.0, 0, 0, 0.0),
        (0.34, 0, 0, 0.0),
        (0.5, 1, 1, 50.0),
        (1.0, 1, 1, 100.0),
    ],
)
def test_sac_maps_vsi_with_idle_band(
    mapper: DRLAgentContinuousActionMap,
    action: float,
    expected_on: int,
    expected_loading: int,
    expected_set_point: float,
) -> None:
    result = mapped_action(mapper, [-1.0, -1.0, -1.0, action])

    assert result["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] == expected_on
    assert result["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] == expected_loading
    assert result["HNHT_VSIStorageSystem_setSetPoint_fSetPointAlgorithm"] == pytest.approx(expected_set_point)


@pytest.mark.parametrize("action", [np.array([0.0, 0.0]), np.array([0.0, 0.0, 0.0, 1.1])])
def test_sac_rejects_invalid_actions(mapper: DRLAgentContinuousActionMap, action: np.ndarray) -> None:
    with pytest.raises(ValueError, match=r"Expected action shape|within \[-1, 1\]"):
        mapper.map_action(action)
