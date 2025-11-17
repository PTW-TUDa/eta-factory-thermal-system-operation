import numpy as np
from gymnasium import spaces


class AutomaticActionSpace:
    def __init__(self):
        """
        Automatic Mode does not require any actions
        """
        self._action_space = spaces.MultiDiscrete(np.full(0, 2))

    @property
    def action_space(self):
        """
        Return the action space.

        :return: gymnasium.spaces.MultiDiscrete
        """
        return self._action_space

    def map_action(self, actions: np.array) -> np.array:
        return actions


class RuleBasedActionSpace:
    def __init__(self):
        """
        Rule Based action space does require 5 discrete actions (on/off)
        """
        self._action_space = spaces.MultiDiscrete(np.full(5, 2))

    @property
    def action_space(self):
        """
        Return the action space.

        :return: gymnasium.spaces.MultiDiscrete
        """
        return self._action_space

    def map_action(self, actions: np.array) -> np.array:
        return actions


class DRLAgentActionSpace:
    def __init__(self):
        """
        Defines default action for chp1, chp2 and boiler, while vsi is operated with one action [-1, 0, 1]
        """
        action_space_dimension = [2, 2, 2, 3]
        self._action_space = spaces.MultiDiscrete(action_space_dimension)

    @property
    def action_space(self):
        """
        Return the action space.

        :return: gymnasium.spaces.MultiDiscrete
        """
        return self._action_space

    def map_action(self, action: np.array) -> np.array:
        """
        Map action to control signals: [chp1, chp2, boiler, bsetstatuson, bloading]

        :param action: List or np.array with values: [0/1, 0/1, 0/1, 0/1/2]
        :return: List of control values.
        """
        chp1, chp2, boiler, vsi = action

        if vsi == 0:  # discharge
            bsetstatuson, bloading = 1, 0
        elif vsi == 1:  # idle
            bsetstatuson, bloading = 0, 0
        elif vsi == 2:  # charge
            bsetstatuson, bloading = 1, 1
        else:
            raise ValueError(f"Invalid VSI action: {vsi}")

        return np.array([chp1, chp2, boiler, bsetstatuson, bloading])
