from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (
    build_real_world_dataset,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.simulation.prepare import (
    read_agent_observation_names,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.reward_calculation import (
    RewardCalculator,
)

IQL_DATA_SOURCES = Path(__file__).parents[1] / "eta_hnht_only" / "experiments" / "rl" / "iql" / "data_sources"
STATE_FILE = IQL_DATA_SOURCES / "simulation" / "state_variables.csv"
COLLECTION_STATE_FILE = IQL_DATA_SOURCES / "simulation" / "state_variables_automatic_transition_recording.csv"
REWARD_SETTINGS = {
    "chp1_switching_costs": 0.4,
    "chp2_switching_costs": 0.4,
    "chp1_runtime_violation_costs": 25,
    "chp2_runtime_violation_costs": 25,
    "CondensingBoiler_switching_costs": 0.1,
    "vsi_storage_switching_costs": 0.1,
    "chp1_maintenance_costs": 0.41,
    "chp2_maintenance_costs": 0.41,
    "termination_costs": 200,
    "temperature_costs": 0.004,
}


def _complete_prepared_data() -> pd.DataFrame:
    index = pd.date_range("2024-08-10", periods=4, freq="180s")
    columns = set(read_agent_observation_names(STATE_FILE)) | set(RewardCalculator.REQUIRED_STATE_KEYS)
    data = pd.DataFrame(1.0, index=index, columns=sorted(columns))
    data["HNHT_localState_fLowerTemperature"] = 50.0
    data["HNHT_localState_fMidTemperature"] = 55.0
    data["HNHT_localState_fUpperTemperature"] = 60.0
    data["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"] = 50.0
    data["HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature"] = 55.0
    data["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"] = 60.0
    data["HNHT_CHP1System_CHP_bStatusOn"] = 0.0
    data["HNHT_CHP2System_CHP_bStatusOn"] = 0.0
    data["HNHT_CondensingBoilerSystem_controlState_bStatusOn"] = 0.0
    data["HNHT_VSIStorageSystem_controlState_bStatusOn"] = 0.0
    data["HNHT_VSIStorageSystem_localState_bLoading"] = 0.0
    data["Strategy_localState_bAlgorithmPermission_HNHT"] = 1.0
    data["bProductionModeActivated"] = 0.0
    data["bHeatingModeActivated"] = 1.0
    data["HNHT_CHP1System_CHP_runtime"] = 0.0
    data["HNHT_CHP2System_CHP_runtime"] = 0.0
    data["absolute_temperature_error"] = 0.0
    data["HNHT_CHP1System_P_el"] = 0.0
    data["HNHT_CHP2System_P_el"] = 0.0
    data["hnht_electricity_consumption"] = 0.0
    data["eta_without_hnht_electric_power"] = 10.0
    data["hnht_gas_consumption"] = 0.0
    data["price_electricity_00h"] = 0.2
    data["feed_in_tariff"] = 0.1
    data["chp_remuneration_self_consumption"] = 0.05
    data["price_gas_00h"] = 0.08
    return data


def test_policy_state_file_excludes_collection_only_action_recovery_fields() -> None:
    policy_names = read_agent_observation_names(STATE_FILE)
    collection_names = read_agent_observation_names(COLLECTION_STATE_FILE)

    assert "HNHT_CHP1System_selectSetPoint_fSetPoint" not in policy_names
    assert "HNHT_CHP1System_selectSetPoint_fSetPoint" in collection_names
    assert len(policy_names) == 19


def test_build_real_world_dataset_encodes_recovered_component_actions() -> None:
    data = _complete_prepared_data()

    dataset = build_real_world_dataset.build_real_world_dataset(
        data,
        state_file=STATE_FILE,
        reward_settings=REWARD_SETTINGS,
        sampling_time_seconds=180,
        action_recovery=lambda current, following: np.asarray([0, 1, 2, 1]),
    )

    assert dataset.n_transitions == 3
    assert dataset.actions.tolist() == [16, 16, 16]
    assert dataset.timestep.tolist() == [0, 1, 2]
    assert dataset.truncated.tolist() == [False, False, True]
    assert dataset.observation_names == read_agent_observation_names(STATE_FILE)


def test_build_real_world_dataset_rejects_incomplete_input() -> None:
    data = _complete_prepared_data()
    data.loc[data.index[1], "total_thermal_load"] = np.nan

    with pytest.raises(ValueError, match=r"missing or non-finite.*total_thermal_load"):
        build_real_world_dataset.build_real_world_dataset(
            data,
            state_file=STATE_FILE,
            reward_settings=REWARD_SETTINGS,
            sampling_time_seconds=180,
            action_recovery=lambda current, following: np.asarray([0, 1, 2, 1]),
        )
