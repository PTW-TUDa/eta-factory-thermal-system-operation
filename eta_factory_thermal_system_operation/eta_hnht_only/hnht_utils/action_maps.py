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


class DRLAgentDiscreteActionMap(BaseActionMap):
    """Expose the existing four-component DRL action space as one discrete action."""

    N_COMPONENT_ACTIONS = 3
    N_COMPONENTS = 4
    N_ACTIONS = N_COMPONENT_ACTIONS**N_COMPONENTS

    def __init__(self, state_config_actions: list[str]) -> None:
        super().__init__(state_config_actions)
        self._action_space = spaces.Discrete(self.N_ACTIONS)
        self._multidiscrete_action_map = DRLAgentMultiDiscreteActionMap(state_config_actions)

    @property
    def action_space(self) -> Space:
        return self._action_space

    @classmethod
    def decode_action(cls, action: int | np.integer | np.ndarray) -> np.ndarray:
        """
        Decode one action in ``[0, 80]`` into the four-component action vector.

        The discrete action is interpreted as a base-3 number with component
        order ``[CHP1, CHP2, boiler, VSI]``. Each component can take one of
        three choices. For CHP1, CHP2, and boiler, ``0`` means off, ``1`` means
        on with 59 degrees C set point, and ``2`` means on with 74 degrees C
        set point. For the VSI, ``0`` means discharge, ``1`` means idle, and
        ``2`` means charge.

        Example: action ``5`` is decoded as base-3 digits ``[0, 0, 1, 2]``,
        i.e. CHP1 off, CHP2 off, boiler on at 59 degrees C, and VSI charging.
        """
        action_array = np.asarray(action)
        if action_array.size != 1:
            raise ValueError(f"Expected one discrete action, got shape {action_array.shape}.")

        action_value = int(action_array.item())
        if action_value < 0 or action_value >= cls.N_ACTIONS:
            raise ValueError(f"Discrete action must be between 0 and {cls.N_ACTIONS - 1}, got {action_value}.")

        component_actions = np.empty(cls.N_COMPONENTS, dtype=np.int64)
        for index in range(cls.N_COMPONENTS - 1, -1, -1):
            action_value, component_actions[index] = divmod(action_value, cls.N_COMPONENT_ACTIONS)
        return component_actions

    def map_action(self, action: int | np.integer | np.ndarray) -> np.ndarray:
        component_actions = self.decode_action(action)
        return self._multidiscrete_action_map.map_action(component_actions)


class MPCActionMapLive(BaseActionMap):
    def __init__(self, state_config_actions: list[str]) -> None:
        """
        Defines default action for chp1, chp2 and boiler, while vsi is operated with one action [-1, 0, 1]
        """
        super().__init__(state_config_actions)

        # MpcAgent requires a Box action space.
        # Action vector order: [u_chp1, u_chp2, u_cb, q_vsi, cb_target_temp]
        self._action_space = spaces.Box(
            low=np.array([0.0, 0.0, 0.0, -200.0, -1.0], dtype=np.float32),
            high=np.array([1.0, 1.0, 10.0, 200.0, 200.0], dtype=np.float32),
            shape=(5,),
            dtype=np.float32,
        )

    @property
    def action_space(self) -> Space:
        """
        Return the action space.

        :return: gymnasium.spaces.MultiDiscrete
        """
        return self._action_space

    def map_action(self, action: np.array) -> np.array:
        """
        Map action to control signals: [chp1, chp2, boiler_on, bsetstatuson, bloading, boiler_temp]

        :param action: List or np.array with values: [0/1, 0/1, 0/1, float, float]
        :return: List of control values.
        """
        chp1, chp2, cb, vsi_power, cb_target_temp = action

        # First switch on the system, then open the RV (Regelventil), then switch on the CHP and change its mode to %
        # This is also done in config
        if chp1 >= 0.5:
            chp1_system_on = 1
            chp1_on = 1
            chp1_set_point = chp1 * 100
        else:
            chp1_system_on = 0
            chp1_on = 0
            chp1_set_point = 0

        # First switch on the system, then open the RV (Regelventil), then switch on the CHP and change its mode to %
        # This is also done in config
        if chp2 >= 0.5:
            chp2_system_on = 1
            chp2_on = 1
            chp2_set_point = chp2 * 100
        else:
            chp2_system_on = 0
            chp2_on = 0
            chp2_set_point = 0

        # condensing boiler only on/off
        boiler = 1 if cb > 0 else 0

        # vsi one of three states off, on/loading, on/discharging
        if vsi_power > 0.5:  # discharge
            bsetstatuson, bloading = 1, 0
        elif vsi_power < -0.5:  # charge
            bsetstatuson, bloading = 1, 1
        else:  # idle
            bsetstatuson, bloading = 0, 0

        return {
            "HNHT_CHP1System_control_bSetStatusOnAlgorithm": chp1_system_on,
            "HNHT_CHP1System_CHP_control_bSetStatusOnAlgorithm": chp1_on,
            "HNHT_CHP1System_CHP_setSetPoint_fSetPointAlgorithm": float(chp1_set_point),
            "HNHT_CHP2System_control_bSetStatusOnAlgorithm": chp2_system_on,
            "HNHT_CHP2System_CHP_control_bSetStatusOnAlgorithm": chp2_on,
            "HNHT_CHP2System_CHP_setSetPoint_fSetPointAlgorithm": float(chp2_set_point),
            "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm": boiler,
            "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm": float(cb_target_temp),
            "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm": bsetstatuson,
            "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm": bloading,
        }


class MPCActionMapSim(BaseActionMap):
    # This code is close to the MPCLive above but different actions are needed for the simulation
    # The difference is that in the SIM the RVs need to be switched on via an action
    # which is done for the live environment in the live_config
    def __init__(self, state_config_actions: list[str]) -> None:
        """
        Defines default action for chp1, chp2 and boiler, while vsi is operated with one action [-1, 0, 1]
        """
        super().__init__(state_config_actions)

        # MpcAgent requires a Box action space.
        # Action vector order: [chp1, chp2, cb, vsi_power, cb_target_temp]
        self._action_space = spaces.Box(
            low=np.array([0.0, 0.0, 0.0, -200.0, -1.0], dtype=np.float32),
            high=np.array([1.0, 1.0, 10.0, 200.0, 200.0], dtype=np.float32),
            shape=(5,),
            dtype=np.float32,
        )

    @property
    def action_space(self) -> Space:
        """
        Return the action space.

        :return: gymnasium.spaces.MultiDiscrete
        """
        return self._action_space

    def map_action(self, action: np.array) -> np.array:
        """
        Map action to control signals: [chp1, chp2, boiler_on, bsetstatuson, bloading, boiler_temp]

        :param action: List or np.array with values: [0/1, 0/1, 0/1, float, float]
        :return: List of control values.
        """
        chp1, chp2, cb, vsi_power, cb_target_temp = action

        # First switch on the system, then open the RV (Regelventil), then switch on the CHP and change its mode to %
        if chp1 >= 0.5:
            chp1_system_on = 1
            chp1_on = 1
            chp1_set_point = chp1 * 100
        else:
            chp1_system_on = 0
            chp1_on = 0
            chp1_set_point = 0

        # First switch on the system, then open the RV (Regelventil), then switch on the CHP and change its mode to %
        if chp2 >= 0.5:
            chp2_system_on = 1
            chp2_on = 1
            chp2_set_point = chp2 * 100
        else:
            chp2_system_on = 0
            chp2_on = 0
            chp2_set_point = 0

        # RV always open and parameter set to 0
        rv1_on = 1
        rv1_set_point = 100
        chp1_parameters = 0
        rv2_on = 1
        rv2_set_point = 100
        chp2_parameters = 0

        # condensing boiler only on/off
        boiler = 1 if cb > 0 else 0

        # vsi one of three states: off, on/loading, on/discharging
        if vsi_power > 0.5:  # discharge
            bsetstatuson, bloading = 1, 0
        elif vsi_power < -0.5:  # charge
            bsetstatuson, bloading = 1, 1
        else:  # idle
            bsetstatuson, bloading = 0, 0

        return {
            "HNHT_CHP1System_control_bSetStatusOnAlgorithm": chp1_system_on,
            "HNHT_CHP2System_control_bSetStatusOnAlgorithm": chp2_system_on,
            "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm": boiler,
            "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm": bsetstatuson,
            "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm": bloading,
            "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm": float(cb_target_temp),
            "HNHT_CHP1System_RV32x_control_bSetStatusOnAlgorithm": rv1_on,
            "HNHT_CHP1System_RV32x_setSetPoint_fSetPointAlgorithm": rv1_set_point,
            "HNHT_CHP1System_CHP_control_bSetStatusOnAlgorithm": chp1_on,
            "HNHT_CHP1System_CHP_localSetParameters_nControlModeAlgorithm": chp1_parameters,
            "HNHT_CHP1System_CHP_setSetPoint_fSetPointAlgorithm": float(chp1_set_point),
            "HNHT_CHP2System_RV32x_control_bSetStatusOnAlgorithm": rv2_on,
            "HNHT_CHP2System_RV32x_setSetPoint_fSetPointAlgorithm": rv2_set_point,
            "HNHT_CHP2System_CHP_control_bSetStatusOnAlgorithm": chp2_on,
            "HNHT_CHP2System_CHP_localSetParameters_nControlModeAlgorithm": chp2_parameters,
            "HNHT_CHP2System_CHP_setSetPoint_fSetPointAlgorithm": float(chp2_set_point),
        }
