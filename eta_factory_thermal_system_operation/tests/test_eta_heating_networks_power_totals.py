import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.environment.eta_heating_networks_sim import (
    HeatingNetworks,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.evaluation import EpisodeEvaluator


def test_supply_security_evaluates_hnht_and_hnlt() -> None:
    episode_df = pd.DataFrame(
        {
            "bProductionModeActivated": [False, False, True, True],
            "HNHT_localState_fUpperTemperature": [55.0, 50.0, 70.0, 65.0],
            "HNLT_localState_fMidTemperature": [40.0, 56.0, 33.0, 41.0],
            "Strategy_localState_bAlgorithmPermission_HNHT": [1, 0, 1, 1],
            "Strategy_localState_bAlgorithmPermission_HNLT": [1, 0, 1, 1],
        }
    )
    evaluator = EpisodeEvaluator(None, episode_df, sampling_time=900, episode_duration=3600)

    result = evaluator._calculate_supply_security(
        episode_duration_in_hours=1.0,
        sampling_time_in_hours=0.25,
    )

    assert result["hnht_exceeded_temperature_limits_abs"] == 0.25
    assert result["hnht_exceeded_temperature_limits_relative"] == 25.0
    assert result["hnht_rmse"] == pytest.approx(np.sqrt(12.5))
    assert result["hnlt_exceeded_temperature_limits_abs"] == 0.25
    assert result["hnlt_exceeded_temperature_limits_relative"] == 25.0
    assert result["hnlt_heating_rmse"] == 0.5
    assert result["hnlt_cooling_rmse"] == pytest.approx(np.sqrt(25.25))


def test_energy_costs_use_hnht_hnlt_names() -> None:
    costs, feed_in, self_consumption = EpisodeEvaluator.calc_energy_costs(
        sampling_time=3600,
        p_chp=-10,
        p_hnht_hnlt=5,
        p_eta_without_hnht_hnlt=50,
        c_el_price=0.2,
        c_feed_in_tariff=0.1,
        c_self_consumption_remuneration=0.05,
    )

    assert costs == 1.0
    assert feed_in == 0.0
    assert self_consumption == -0.5


def test_heating_networks_power_totals_include_exported_components() -> None:
    environment = object.__new__(HeatingNetworks)
    electrical_inputs = (
        "HNHT_CHP1System_P_el",
        "HNHT_CHP1System_PU32x_P_el",
        "HNHT_CHP2System_P_el",
        "HNHT_CHP2System_PU32x_P_el",
        "HNHT_VSIStorageSystem_PU305_P_el",
        "HNHT_VSIStorageSystem_PU306_P_el",
        "HNHT_HNLT_HeatExchanger1System_PU215_P_el",
        "HNHT_HNLT_HeatExchanger1System_PU315_P_el",
        "HNHT_HNLT_HeatPump1System_P_el",
        "HNHT_HNLT_HeatPump1System_PU242_P_el",
        "HNLT_HVFASystem_PU7x0_P_el",
        "HNLT_HVFASystem_PUx05_P_el",
        "HNLT_OuterCapillaryTubeMats_PU235_P_el",
        "HNLT_OuterCapillaryTubeMats_PU600_P_el",
    )
    environment.state = {name: np.array([0.0]) for name in electrical_inputs}
    environment.state.update(
        {
            "HNHT_CHP1System_P_el": np.array([-10.0]),
            "HNHT_VSIStorageSystem_PU305_P_el": np.array([2.0]),
            "HNLT_OuterCapillaryTubeMats_PU235_P_el": np.array([1.0]),
            "HNLT_OuterCapillaryTubeMats_PU600_P_el": np.array([0.5]),
            "HNHT_CHP1System_P_gas": np.array([5.0]),
            "HNHT_CHP2System_P_gas": np.array([6.0]),
            "HNHT_CondensingBoilerSystem_P_gas": np.array([7.0]),
            "bProductionModeActivated": np.array([False]),
            "HNHT_localState_fUpperTemperature": np.array([55.0]),
            "HNHT_CHP1System_CHP_bStatusOn": np.array([False]),
            "HNHT_CHP2System_CHP_bStatusOn": np.array([False]),
        }
    )
    environment.previous_state = {}
    environment.sampling_time = 180

    environment._calc_additional_state_variables()

    assert environment.state["electricity_consumption"] == -6.5
    assert environment.state["gas_consumption"] == 18.0
    assert "total_thermal_load" not in environment.state
    assert "HNHT_VSIStorageSystem_runtime" not in environment.state

    episode_df = pd.DataFrame(
        {
            name: [environment.state[name].item()]
            for name in (
                "electricity_consumption",
                "gas_consumption",
                "HNHT_CHP1System_P_el",
                "HNHT_CHP2System_P_el",
            )
        }
    )
    evaluator = EpisodeEvaluator(None, episode_df, sampling_time=180, episode_duration=180)
    totals = evaluator._calculate_energy_consumption_totals(sampling_time_in_hours=0.05)

    assert totals["energy_electrical_consumption"] == pytest.approx(0.175)
    assert totals["energy_electrical_production"] == 0.5
    assert totals["energy_gas_consumption"] == 0.9
