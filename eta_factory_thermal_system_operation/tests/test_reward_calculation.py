from __future__ import annotations

import numpy as np
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.reward_calculation import RewardCalculator


@pytest.fixture
def reward_calculator() -> RewardCalculator:
    """Create a calculator with deterministic reward settings."""
    calculator = RewardCalculator.__new__(RewardCalculator)
    calculator.sampling_time = 3600.0
    calculator.reward_settings = {
        "chp1_maintenance_costs": 0.41,
        "chp2_maintenance_costs": 0.41,
        "temperature_costs": 0.004,
        "chp1_switching_costs": 0.4,
        "chp2_switching_costs": 0.4,
        "CondensingBoiler_switching_costs": 0.1,
        "vsi_storage_switching_costs": 0.1,
        "termination_costs": 200.0,
        "chp1_runtime_violation_costs": 25.0,
        "chp2_runtime_violation_costs": 0.0,
    }
    calculator.hnht_only_system_data = {
        "chp1": {"min_runtime": {"value": 3.0}},
        "chp2": {"min_runtime": {"value": 3.0}},
    }
    return calculator


def _state(**overrides: float) -> dict[str, np.ndarray]:
    state = {
        "HNHT_CHP1System_P_el": np.array([-2.0]),
        "HNHT_CHP2System_P_el": np.array([0.0]),
        "hnht_electricity_consumption": np.array([4.0]),
        "eta_without_hnht_electric_power": np.array([10.0]),
        "price_electricity_00h": np.array([0.2]),
        "feed_in_tariff": np.array([0.1]),
        "chp_remuneration_self_consumption": np.array([0.05]),
        "price_gas_00h": np.array([0.3]),
        "hnht_gas_consumption": np.array([10.0]),
        "HNHT_CHP1System_CHP_bStatusOn": np.array([0.0]),
        "HNHT_CHP2System_CHP_bStatusOn": np.array([1.0]),
        "HNHT_CondensingBoilerSystem_controlState_bStatusOn": np.array([1.0]),
        "HNHT_VSIStorageSystem_controlState_bStatusOn": np.array([1.0]),
        "HNHT_VSIStorageSystem_localState_bLoading": np.array([1.0]),
        "absolute_temperature_error": np.array([2.0]),
        "HNHT_localState_fLowerTemperature": np.array([66.0]),
        "Strategy_localState_bAlgorithmPermission_HNHT": np.array([False]),
    }
    state.update({key: np.array([value]) for key, value in overrides.items()})
    return state


def test_calc_reward_calculates_and_aggregates_all_reward_components(reward_calculator: RewardCalculator) -> None:
    state = _state()
    previous_state = _state(
        HNHT_CHP1System_CHP_bStatusOn=1.0,
        HNHT_CHP2System_CHP_bStatusOn=0.0,
        HNHT_CondensingBoilerSystem_controlState_bStatusOn=0.0,
        HNHT_VSIStorageSystem_controlState_bStatusOn=0.0,
        HNHT_VSIStorageSystem_localState_bLoading=0.0,
        HNHT_CHP1System_CHP_runtime=2.0,
        Strategy_localState_bAlgorithmPermission_HNHT=True,
    )

    reward = reward_calculator.calc_reward(state, previous_state, n_steps=1)

    assert state["electricity_costs"] == pytest.approx(0.8)
    assert state["remuneration_feed_in"] == pytest.approx(0.0)
    assert state["remuneration_self_consumption"] == pytest.approx(-0.1)
    assert state["gas_costs"] == pytest.approx(3.0)
    assert state["maintenance_costs"] == pytest.approx(0.41)
    assert state["temperature_costs"] == pytest.approx(0.02)
    assert state["switching_costs"] == pytest.approx(0.7)
    assert state["runtime_violation_costs"] == pytest.approx(25.0)
    assert state["termination_costs"] == pytest.approx(200.0)
    assert state["reward_total"] == pytest.approx(229.83)
    assert reward == pytest.approx(-229.83)


def test_calc_reward_has_no_costs_for_zero_baseline(reward_calculator: RewardCalculator) -> None:
    state = _state(
        HNHT_CHP1System_P_el=0.0,
        hnht_electricity_consumption=0.0,
        eta_without_hnht_electric_power=0.0,
        price_gas_00h=0.0,
        hnht_gas_consumption=0.0,
        HNHT_CHP2System_CHP_bStatusOn=0.0,
        HNHT_CondensingBoilerSystem_controlState_bStatusOn=0.0,
        HNHT_VSIStorageSystem_controlState_bStatusOn=0.0,
        HNHT_VSIStorageSystem_localState_bLoading=0.0,
        absolute_temperature_error=0.0,
        HNHT_localState_fLowerTemperature=65.0,
        Strategy_localState_bAlgorithmPermission_HNHT=True,
    )

    reward = reward_calculator.calc_reward(state, previous_state={}, n_steps=0)

    assert state["reward_total"] == pytest.approx(0.0)
    assert reward == pytest.approx(0.0)


def test_termination_costs_apply_once_per_continuous_permission_violation(reward_calculator: RewardCalculator) -> None:
    permission_key = "Strategy_localState_bAlgorithmPermission_HNHT"

    state = {permission_key: np.array([False])}
    reward_calculator._calc_termination_costs(state, {permission_key: np.array([True])}, n_steps=1)
    assert state["termination_costs"] == 200.0

    reward_calculator._calc_termination_costs(state, {permission_key: np.array([False])}, n_steps=2)
    assert state["termination_costs"] == 0.0

    reward_calculator._calc_termination_costs(state, {permission_key: np.array([True])}, n_steps=3)
    assert state["termination_costs"] == 200.0


@pytest.mark.parametrize("sampling_time", [60.0, 180.0])
def test_runtime_violation_uses_runtime_in_hours_independent_of_sampling_time(
    reward_calculator: RewardCalculator, sampling_time: float
) -> None:
    """The environments accumulate runtime as ``sampling_time / 3600`` hours."""
    reward_calculator.sampling_time = sampling_time
    status_key = "HNHT_CHP1System_CHP_bStatusOn"
    runtime_key = "HNHT_CHP1System_CHP_runtime"
    state = {status_key: np.array([False])}
    previous_state = {status_key: np.array([True]), runtime_key: np.array([3.0 - sampling_time / 3600])}

    reward_calculator._runtime_violation_costs(state, previous_state, n_steps=1)

    assert state["runtime_violation_costs"] == 25.0
