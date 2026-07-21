from __future__ import annotations

import numpy as np
import pytest
from gymnasium import spaces

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    DRLAgentDiscreteActionMap,
    DRLAgentMultiDiscreteActionMap,
)

STATE_ACTIONS = [
    "HNHT_CHP1System_control_bSetStatusOnAlgorithm",
    "HNHT_CHP2System_control_bSetStatusOnAlgorithm",
    "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm",
    "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm",
    "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm",
    "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm",
    "HNHT_CHP2System_setSetPoint_fSetPointAlgorithm",
    "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm",
]


def test_qrdqn_action_space_is_discrete_81() -> None:
    mapper = DRLAgentDiscreteActionMap(STATE_ACTIONS)
    assert mapper.action_space == spaces.Discrete(81)


@pytest.mark.parametrize("discrete_action", range(81))
def test_qrdqn_decodes_to_four_valid_component_actions(discrete_action: int) -> None:
    component_actions = DRLAgentDiscreteActionMap.decode_action(discrete_action)
    assert component_actions.shape == (4,)
    assert np.all((component_actions >= 0) & (component_actions <= 2))


def test_qrdqn_decodes_all_action_combinations_once() -> None:
    combinations = {tuple(DRLAgentDiscreteActionMap.decode_action(discrete_action)) for discrete_action in range(81)}
    assert len(combinations) == 81


@pytest.mark.parametrize("discrete_action", range(81))
def test_qrdqn_mapping_matches_multidiscrete_mapping(discrete_action: int) -> None:
    discrete_mapper = DRLAgentDiscreteActionMap(STATE_ACTIONS)
    multidiscrete_mapper = DRLAgentMultiDiscreteActionMap(STATE_ACTIONS)
    component_actions = discrete_mapper.decode_action(discrete_action)

    np.testing.assert_array_equal(
        discrete_mapper.map_action(discrete_action),
        multidiscrete_mapper.map_action(component_actions),
    )


@pytest.mark.parametrize("invalid_action", [-1, 81, np.array([1, 2])])
def test_qrdqn_rejects_invalid_discrete_action(invalid_action: int | np.ndarray) -> None:
    with pytest.raises(ValueError, match=r"Expected one discrete action|Discrete action must be"):
        DRLAgentDiscreteActionMap.decode_action(invalid_action)
