from __future__ import annotations

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import DRLAgentMultiDiscreteActionMap


def test_mas_action_map_chp_off_setpoint_zero() -> None:
    state_actions = [
        "HNHT_CHP1System_control_bSetStatusOnAlgorithm",
        "HNHT_CHP2System_control_bSetStatusOnAlgorithm",
        "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm",
        "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm",
        "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm",
        "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm",
        "HNHT_CHP2System_setSetPoint_fSetPointAlgorithm",
        "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm",
    ]
    mapper = DRLAgentMultiDiscreteActionMap(state_actions)
    mapped = mapper.map_action(np.array([0, 1, 1, 1]))
    assert mapped[0] == 0
    assert mapped[5] == 0
    assert mapped[1] == 1
    assert mapped[2] == 1


def test_mas_action_map_vsi_modes() -> None:
    state_actions = [
        "HNHT_CHP1System_control_bSetStatusOnAlgorithm",
        "HNHT_CHP2System_control_bSetStatusOnAlgorithm",
        "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm",
        "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm",
        "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm",
        "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm",
        "HNHT_CHP2System_setSetPoint_fSetPointAlgorithm",
        "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm",
    ]
    mapper = DRLAgentMultiDiscreteActionMap(state_actions)
    discharge = mapper.map_action(np.array([0, 0, 0, 0]))
    idle = mapper.map_action(np.array([0, 0, 0, 1]))
    charge = mapper.map_action(np.array([0, 0, 0, 2]))
    assert discharge[3] == 1
    assert discharge[4] == 0
    assert idle[3] == 0
    assert idle[4] == 0
    assert charge[3] == 1
    assert charge[4] == 1
