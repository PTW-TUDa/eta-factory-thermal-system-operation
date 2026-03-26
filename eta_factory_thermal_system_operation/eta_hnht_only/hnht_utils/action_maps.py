import os
from abc import ABC, abstractmethod

import numpy as np
from gymnasium import spaces
from gymnasium.spaces.space import Space


class BaseActionMap(ABC):
    """
    Base class for all action maps.
    """

    def __init__(self, state_config_actions: list[str]) -> None:
        self.state_config_actions = state_config_actions

    @property
    @abstractmethod
    def action_space(self) -> Space:
        """
        Return the action space of the action map.
        """
        raise NotImplementedError

    @abstractmethod
    def map_action(self, actions: np.array) -> np.array:
        """Map the action to control signals."""
        raise NotImplementedError

    def _dict_to_action(self, action: dict[str, int | float | bool | None]) -> np.ndarray:
        """Convert an action dict to an eta-ctrl action vector."""

        # check if any values have not been set (are still None)
        missing = [k for k, v in action.items() if v is None]
        if missing:
            raise ValueError(f"Actions not set: {missing}")

        # check for correct orders of keys
        if set(action.keys()) != set(self.state_config_actions):
            raise ValueError(
                "Action keys do not match state_config_actions.\n"
                f"Expected: {self.state_config_actions}\n"
                f"Got: {list(action.keys())}"
            )

        return np.asarray(list(action.values()))


class AutomaticActionMap(BaseActionMap):
    def __init__(self, state_config_actions: list[str]) -> None:
        super().__init__(state_config_actions)
        """
        Automatic Mode does not require any actions
        """
        self._action_space = spaces.MultiDiscrete(np.full(0, 2))

    @property
    def action_space(self) -> Space:
        """
        Return the action space.

        :return: gymnasium.spaces.MultiDiscrete
        """
        return self._action_space

    def map_action(self, actions: np.array) -> np.array:
        return actions


class RuleBasedActionMap(BaseActionMap):
    def __init__(self, state_config_actions: list[str]) -> None:
        super().__init__(state_config_actions)
        """
        Rule Based action space does require 5 discrete actions (on/off)
        """
        self._action_space = spaces.MultiDiscrete(np.full(5, 2))

    @property
    def action_space(self) -> Space:
        """
        Return the action space.

        :return: gymnasium.spaces.MultiDiscrete
        """
        return self._action_space

    def map_action(self, actions: np.array) -> np.array:
        return actions


class DRLAgentMultiDiscreteActionMap(BaseActionMap):
    """
    Defines default action for chp1, chp2 and boiler, while vsi is operated with one action [-1, 0, 1]
    chp1, chp2: 0 (off), 1 (feed temperature 59 °C), 2 (feed temperature 74 °C)
    boiler: 0 (off), 1 (feed temperature 59 °C), 2 (feed temperature 74 °C)
    vsi: -1 (discharge), 0 (idle), 1 (charge)

    """

    def __init__(self, state_config_actions: list[str]) -> None:
        super().__init__(state_config_actions)

        action_space_dimension = [3, 3, 3, 3]  # chp1, chp2, boiler, vsi
        self._action_space: Space = spaces.MultiDiscrete(action_space_dimension)

    @property
    def action_space(self) -> Space:
        return self._action_space

    def map_action(self, action: np.array) -> np.array:
        """
        Map action to control signals: [chp1, chp2, boiler, bsetstatuson, bloading]

        :param action: List or np.array with values: [-1/0/1, -1/0/1, -1/0/1, -1/0/1]
        :return: List of control values.
        """
        chp1, chp2, boiler, vsi = map(int, action)
        # get a dict with all action names set to None
        mapped_actions = dict.fromkeys(self.state_config_actions, None)

        self._map_chp1(mapped_actions, chp1)
        self._map_chp2(mapped_actions, chp2)
        self._map_boiler(mapped_actions, boiler)
        self._map_vsi(mapped_actions, vsi)

        return self._dict_to_action(mapped_actions)

    def _map_chp1(self, mapped_actions: dict[str, object], chp1: int) -> None:
        if chp1 == 0:
            mapped_actions["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] = 0
            mapped_actions["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] = 0
        elif chp1 == 1:
            mapped_actions["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] = 59
        elif chp1 == 2:
            mapped_actions["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] = 74

    def _map_chp2(self, mapped_actions: dict[str, object], chp2: int) -> None:
        if chp2 == 0:
            mapped_actions["HNHT_CHP2System_control_bSetStatusOnAlgorithm"] = 0
            mapped_actions["HNHT_CHP2System_setSetPoint_fSetPointAlgorithm"] = 0
        elif chp2 == 1:
            mapped_actions["HNHT_CHP2System_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CHP2System_setSetPoint_fSetPointAlgorithm"] = 59
        elif chp2 == 2:
            mapped_actions["HNHT_CHP2System_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CHP2System_setSetPoint_fSetPointAlgorithm"] = 74

    def _map_boiler(self, mapped_actions: dict[str, object], boiler: int) -> None:
        if boiler == 0:
            mapped_actions["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = 0
            mapped_actions["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] = 0
        elif boiler == 1:
            mapped_actions["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] = 59
        elif boiler == 2:
            mapped_actions["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] = 74

    def _map_vsi(self, mapped_actions: dict[str, object], vsi: int) -> None:
        """
        fSetPointAlgorithm is not required to be defined, as pumps are operating at minimum operating point of 34 %
        if fSetPointAlgorithm = 0
        """
        if vsi == 0:  # discharge
            mapped_actions["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] = 0
        elif vsi == 1:  # idle
            mapped_actions["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] = 0
            mapped_actions["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] = 0
        elif vsi == 2:  # charge
            mapped_actions["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] = 1
        else:
            raise ValueError(f"Invalid VSI action: {vsi}")


class MASActionMap(DRLAgentMultiDiscreteActionMap):
    """
    MAS controller uses the same 4D action semantics as the DRL map.
    """

    def __init__(self, state_config_actions: list[str]) -> None:
        super().__init__(state_config_actions)
        self.mas_low_setpoint = float(os.environ.get("MAS_ACTION_LOW_SETPOINT", "59"))
        self.mas_high_setpoint = float(os.environ.get("MAS_ACTION_HIGH_SETPOINT", "74"))

    def map_action(self, action: np.array) -> np.array:
        # Support optional direct MAS mode where controller returns
        # full actuator vector in state_config action order.
        action_arr = np.asarray(action).reshape(-1)
        if action_arr.size == len(self.state_config_actions):
            return action_arr
        return super().map_action(action_arr)

    def _map_chp1(self, mapped_actions: dict[str, object], chp1: int) -> None:
        if chp1 == 0:
            mapped_actions["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] = 0
            mapped_actions["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] = 0
        elif chp1 == 1:
            mapped_actions["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] = self.mas_low_setpoint
        elif chp1 == 2:
            mapped_actions["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] = self.mas_high_setpoint

    def _map_chp2(self, mapped_actions: dict[str, object], chp2: int) -> None:
        if chp2 == 0:
            mapped_actions["HNHT_CHP2System_control_bSetStatusOnAlgorithm"] = 0
            mapped_actions["HNHT_CHP2System_setSetPoint_fSetPointAlgorithm"] = 0
        elif chp2 == 1:
            mapped_actions["HNHT_CHP2System_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CHP2System_setSetPoint_fSetPointAlgorithm"] = self.mas_low_setpoint
        elif chp2 == 2:
            mapped_actions["HNHT_CHP2System_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CHP2System_setSetPoint_fSetPointAlgorithm"] = self.mas_high_setpoint

    def _map_boiler(self, mapped_actions: dict[str, object], boiler: int) -> None:
        if boiler == 0:
            mapped_actions["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = 0
            mapped_actions["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] = 0
        elif boiler == 1:
            mapped_actions["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] = self.mas_low_setpoint
        elif boiler == 2:
            mapped_actions["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = 1
            mapped_actions["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] = self.mas_high_setpoint


class MASDirectActionMap(BaseActionMap):
    """
    Direct MAS action map for full actuator vector:
    [chp1_on, chp2_on, boiler_on, vsi_on, vsi_loading, chp1_sp, chp2_sp, boiler_sp]
    """

    def __init__(self, state_config_actions: list[str]) -> None:
        super().__init__(state_config_actions)
        self._action_space = spaces.MultiDiscrete([2, 2, 2, 2, 2, 101, 101, 101])

    @property
    def action_space(self) -> Space:
        return self._action_space

    def map_action(self, actions: np.array) -> np.array:
        return np.asarray(actions).reshape(-1)
