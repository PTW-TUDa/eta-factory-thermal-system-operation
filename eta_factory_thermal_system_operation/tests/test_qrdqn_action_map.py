from __future__ import annotations

import numpy as np
import pytest
from gymnasium import spaces

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    ActionMapConverter,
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


def test_qrdqn_encode_and_decode_are_inverse() -> None:
    for discrete_action in range(81):
        component_actions = DRLAgentDiscreteActionMap.decode_action(discrete_action)
        assert DRLAgentDiscreteActionMap.encode_action(component_actions) == discrete_action


def test_automatic_state_maps_to_qrdqn_action() -> None:
    automatic_state = {
        "HNHT_CHP1System_CHP_bStatusOn": np.array([1]),
        "HNHT_CHP1System_selectSetPoint_fSetPoint": np.array([59.0]),
        "HNHT_CHP2System_CHP_bStatusOn": np.array([1]),
        "HNHT_CHP2System_selectSetPoint_fSetPoint": np.array([74.0]),
        # The selected setpoint, not this contradictory physical value, defines
        # the reconstructed command.
        "HNHT_CHP2System_setPointState_fOperatingPoint": np.array([59.0]),
        "HNHT_CondensingBoilerSystem_controlState_bStatusOn": np.array([0]),
        "HNHT_VSIStorageSystem_controlState_bStatusOn": np.array([1]),
        "HNHT_VSIStorageSystem_localState_bLoading": np.array([1]),
    }

    action = ActionMapConverter.convert(
        np.array([]),
        source_action_map="AutomaticActionMap",
        target_action_map="DRLAgentDiscreteActionMap",
        realized_state=automatic_state,
    )

    np.testing.assert_array_equal(DRLAgentDiscreteActionMap.decode_action(action), np.array([1, 2, 0, 2]))


def test_automatic_conversion_rejects_an_unknown_selected_setpoint() -> None:
    automatic_state = {
        "HNHT_CHP1System_CHP_bStatusOn": np.array([1]),
        "HNHT_CHP1System_selectSetPoint_fSetPoint": np.array([65.0]),
    }

    with pytest.raises(ValueError, match=r"CHP1.*neither 59 °C nor 74 °C"):
        ActionMapConverter.convert(
            np.array([]),
            source_action_map="AutomaticActionMap",
            target_action_map="DRLAgentDiscreteActionMap",
            realized_state=automatic_state,
        )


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
