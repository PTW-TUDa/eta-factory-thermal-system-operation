from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any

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

    @classmethod
    def encode_action(cls, component_actions: np.ndarray) -> int:
        """Encode ``[CHP1, CHP2, boiler, VSI]`` base-3 components as one action."""
        action_array = np.asarray(component_actions, dtype=np.int64)
        if action_array.shape != (cls.N_COMPONENTS,):
            raise ValueError(f"Expected {cls.N_COMPONENTS} component actions, got shape {action_array.shape}.")
        if np.any((action_array < 0) | (action_array >= cls.N_COMPONENT_ACTIONS)):
            raise ValueError(f"Component actions must be in [0, {cls.N_COMPONENT_ACTIONS - 1}], got {action_array}.")

        encoded_action = 0
        for component_action in action_array:
            encoded_action = encoded_action * cls.N_COMPONENT_ACTIONS + int(component_action)
        return encoded_action

    def map_action(self, action: int | np.integer | np.ndarray) -> np.ndarray:
        component_actions = self.decode_action(action)
        return self._multidiscrete_action_map.map_action(component_actions)


class ActionMapConverter:
    """Convert actions between equivalent HNHT action-map representations.

    The multi-discrete representation ``[CHP1, CHP2, boiler, VSI]`` is used as
    the common intermediate representation. Automatic mode has no agent action,
    so its realized component actions are reconstructed from the recorded
    simulation state.
    """

    AUTOMATIC = AutomaticActionMap.__name__
    MULTI_DISCRETE = DRLAgentMultiDiscreteActionMap.__name__
    DISCRETE = DRLAgentDiscreteActionMap.__name__

    @classmethod
    def convert(
        cls,
        action: np.ndarray | int,
        *,
        source_action_map: str,
        target_action_map: str,
        realized_state: Mapping[str, Any] | None = None,
    ) -> np.ndarray | int:
        """Convert one action from ``source_action_map`` to ``target_action_map``.

        ``realized_state`` is required for automatic mode because its empty
        agent action does not describe the internal simulation controls.
        """
        if source_action_map == target_action_map:
            return np.array(action, copy=True)

        component_action = cls._to_multi_discrete(
            action,
            source_action_map=source_action_map,
            realized_state=realized_state,
        )
        if target_action_map == cls.MULTI_DISCRETE:
            return component_action
        if target_action_map == cls.DISCRETE:
            return DRLAgentDiscreteActionMap.encode_action(component_action)
        raise ValueError(f"Unsupported target action map: {target_action_map}")

    @classmethod
    def _to_multi_discrete(
        cls,
        action: np.ndarray | int,
        *,
        source_action_map: str,
        realized_state: Mapping[str, Any] | None,
    ) -> np.ndarray:
        if source_action_map == cls.MULTI_DISCRETE:
            component_action = np.asarray(action, dtype=np.int64)
            if component_action.shape != (DRLAgentDiscreteActionMap.N_COMPONENTS,):
                raise ValueError(f"Invalid multi-discrete action shape: {component_action.shape}")
            return component_action
        if source_action_map == cls.DISCRETE:
            return DRLAgentDiscreteActionMap.decode_action(action)
        if source_action_map == cls.AUTOMATIC:
            if realized_state is None:
                raise ValueError("A realized simulation state is required to convert an automatic action.")
            return cls._automatic_to_multi_discrete(realized_state)
        raise ValueError(f"Unsupported source action map: {source_action_map}")

    @staticmethod
    def _automatic_to_multi_discrete(state: Mapping[str, Any]) -> np.ndarray:  # noqa: PLR0912
        """Reconstruct ``[CHP1, CHP2, boiler, VSI]`` from selected controls.

        The producer mode is determined from ``selectSetPoint.fSetPoint``, which
        is the setpoint selected by the active controller. It must not be
        inferred from ``setPointState.fOperatingPoint`` because the operating
        point is the component's realized physical response. The branches are
        intentionally written out per system so this safety-relevant mapping is
        straightforward to review.
        """

        def scalar(name: str) -> float:
            try:
                return float(np.asarray(state[name]).item())
            except KeyError as error:
                raise KeyError(f"Automatic action conversion requires state variable '{name}'.") from error

        if not bool(scalar("HNHT_CHP1System_CHP_bStatusOn")):
            chp1 = 0
        elif scalar("HNHT_CHP1System_selectSetPoint_fSetPoint") == 59:
            chp1 = 1
        elif scalar("HNHT_CHP1System_selectSetPoint_fSetPoint") == 74:
            chp1 = 2
        else:
            raise ValueError("CHP1 is on, but its selected setpoint is neither 59 °C nor 74 °C.")

        if not bool(scalar("HNHT_CHP2System_CHP_bStatusOn")):
            chp2 = 0
        elif scalar("HNHT_CHP2System_selectSetPoint_fSetPoint") == 59:
            chp2 = 1
        elif scalar("HNHT_CHP2System_selectSetPoint_fSetPoint") == 74:
            chp2 = 2
        else:
            raise ValueError("CHP2 is on, but its selected setpoint is neither 59 °C nor 74 °C.")

        if not bool(scalar("HNHT_CondensingBoilerSystem_controlState_bStatusOn")):
            boiler = 0
        elif scalar("HNHT_CondensingBoilerSystem_selectSetPoint_fSetPoint") == 59:
            boiler = 1
        elif scalar("HNHT_CondensingBoilerSystem_selectSetPoint_fSetPoint") == 74:
            boiler = 2
        else:
            raise ValueError("Boiler is on, but its selected setpoint is neither 59 °C nor 74 °C.")

        # VSI Storage stepoint is always 34 % in automatic mode
        if not bool(scalar("HNHT_VSIStorageSystem_controlState_bStatusOn")):
            vsi = 1
        elif bool(scalar("HNHT_VSIStorageSystem_localState_bLoading")):
            vsi = 2
        else:
            vsi = 0

        return np.array([chp1, chp2, boiler, vsi], dtype=np.int64)


class DRLAgentContinuousActionMap(BaseActionMap):
    """Map four normalized continuous actions to the HNHT control interface.

    Action order: ``[CHP1, CHP2, boiler, VSI]``, with every component in
    ``[-1, 1]``.

    - CHP: ``[-1, 0]`` is off and ``(0, 1]`` maps linearly to 50--100 %
      electrical power in constant-power mode. The control valve (RV) is kept
      open at 100 %.
    - Boiler: ``[-1, 0]`` is off and ``(0, 1]`` maps linearly to a 59--74
      degrees C target temperature.
    - VSI: ``[-1, -0.34)`` discharges at 100--34 %, ``[-0.34, 0.34]`` is off,
      and ``(0.34, 1]`` charges at 34--100 %.
    """

    # SAC actions are float32; use the same representation so +/-0.34 remain
    # part of the closed idle interval after conversion to the action dtype.
    VSI_IDLE_LIMIT = float(np.float32(0.34))

    def __init__(self, state_config_actions: list[str]) -> None:
        super().__init__(state_config_actions)
        self._action_space = spaces.Box(low=-1.0, high=1.0, shape=(4,), dtype=np.float32)

    @property
    def action_space(self) -> Space:
        return self._action_space

    def map_action(self, action: np.ndarray) -> np.ndarray:
        action_array = np.asarray(action, dtype=np.float32)
        if action_array.shape != self._action_space.shape:
            raise ValueError(f"Expected action shape {self._action_space.shape}, got {action_array.shape}.")
        if not self._action_space.contains(action_array):
            raise ValueError(f"Continuous actions must be finite and within [-1, 1], got {action_array}.")

        chp1, chp2, boiler, vsi = map(float, action_array)
        mapped_actions = dict.fromkeys(self.state_config_actions, None)

        self._map_chp(mapped_actions, system="CHP1", action=chp1)
        self._map_chp(mapped_actions, system="CHP2", action=chp2)
        self._map_boiler(mapped_actions, boiler)
        self._map_vsi(mapped_actions, vsi)

        return self._dict_to_action(mapped_actions)

    @staticmethod
    def _map_chp(mapped_actions: dict[str, object], system: str, action: float) -> None:
        is_on = action > 0
        prefix = f"HNHT_{system}System"

        mapped_actions[f"{prefix}_control_bSetStatusOnAlgorithm"] = int(is_on)
        mapped_actions[f"{prefix}_RV32x_control_bSetStatusOnAlgorithm"] = int(is_on)
        mapped_actions[f"{prefix}_RV32x_localSetParameters_nControlModeAlgorithm"] = 0  # position mode
        mapped_actions[f"{prefix}_RV32x_setSetPoint_fSetPointAlgorithm"] = 100  # fully open
        mapped_actions[f"{prefix}_CHP_control_bSetStatusOnAlgorithm"] = int(is_on)
        mapped_actions[f"{prefix}_CHP_localSetParameters_nControlModeAlgorithm"] = 0  # constantpower control mode
        mapped_actions[f"{prefix}_CHP_setSetPoint_fSetPointAlgorithm"] = 50 + 50 * action if is_on else 0

    @staticmethod
    def _map_boiler(mapped_actions: dict[str, object], action: float) -> None:
        is_on = action > 0
        mapped_actions["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = int(is_on)
        mapped_actions["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] = 59 + 15 * action if is_on else 0

    def _map_vsi(self, mapped_actions: dict[str, object], action: float) -> None:
        is_active = abs(action) > self.VSI_IDLE_LIMIT
        mapped_actions["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] = int(is_active)
        mapped_actions["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] = int(is_active and action > 0)
        mapped_actions["HNHT_VSIStorageSystem_setSetPoint_fSetPointAlgorithm"] = abs(action) * 100 if is_active else 0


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
