import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_core.core_utils.evaluation import EpisodeEvaluator
from eta_factory_thermal_system_operation.eta_core.environment.eta_core_sim import ThreeNetworksCore


def test_core_power_totals_include_all_networks() -> None:
    environment = object.__new__(ThreeNetworksCore)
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
        "HNHT_HNLT_HeatPump1System_PU_int_P_el",
        "HNLT_HVFASystem_PU7x0_P_el",
        "HNLT_HVFASystem_PUx05_P_el",
        "HNLT_CN_HeatPump2System_P_el",
        "HNLT_CN_HeatPump2System_PU_int_CN_P_el",
        "HNLT_CN_HeatPump2System_PU_int_HNLT_P_el",
        "CN_eChillerSystem_P_el",
        "CN_eChillerSystem_PU138_P_el",
        "CN_HVFASystem_PU7x0_P_el",
        "CN_HVFASystem_PUx05_P_el",
    )
    environment.state = {name: np.array([0.0]) for name in electrical_inputs}
    environment.state.update(
        {
            "HNHT_CHP1System_P_el": np.array([-10.0]),
            "HNHT_VSIStorageSystem_PU305_P_el": np.array([2.0]),
            "HNLT_CN_HeatPump2System_P_el": np.array([3.0]),
            "CN_eChillerSystem_P_el": np.array([4.0]),
            "HNHT_CHP1System_P_gas": np.array([5.0]),
            "HNHT_CHP2System_P_gas": np.array([6.0]),
            "HNHT_CondensingBoilerSystem_P_gas": np.array([7.0]),
            "bProductionModeActivated": np.array([False]),
            "HNHT_localState_fUpperTemperature": np.array([55.0]),
            "HNHT_Consumer_WMZxxx_sensorState_fHeatFlowRate": np.array([0.0]),
            "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate": np.array([0.0]),
            "HNHT_CHP1System_CHP_bStatusOn": np.array([False]),
            "HNHT_CHP2System_CHP_bStatusOn": np.array([False]),
        }
    )
    environment.previous_state = {}
    environment.sampling_time = 180

    environment._calc_additional_state_variables()

    assert environment.state["electricity_consumption"] == -1.0
    assert environment.state["gas_consumption"] == 18.0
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

    assert totals["energy_electrical_consumption"] == 0.45
    assert totals["energy_electrical_production"] == 0.5
    assert totals["energy_gas_consumption"] == 0.9
