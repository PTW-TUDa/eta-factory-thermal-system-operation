from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from typing import ClassVar

import numpy as np
from gymnasium import spaces
from gymnasium.spaces.space import Space

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.boiler_dispatch import (
    boiler_temperature,
    validate_boiler_dispatch_mode,
)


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


BASELINE_MBC_ACTIONS = (
    "HNHT_CHP1System_control_bSetStatusOnAlgorithm",
    "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm",
    "HNHT_CHP2System_control_bSetStatusOnAlgorithm",
    "HNHT_CHP2System_setSetPoint_fSetPointAlgorithm",
    "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm",
    "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm",
    "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm",
    "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm",
    "HNLT_HVFASystem_control_bSetStatusOnAlgorithm",
    "HNLT_HVFASystem_localSetParameters_bLoadingAlgorithm",
    "HNLT_OuterCapillaryTubeMats_control_bSetStatusOnAlgorithm",
    "HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm",
    "HNHT_HNLT_HeatExchanger1System_control_bSetStatusOnAlgorithm",
    "HNHT_HNLT_HeatExchanger1System_setSetPoint_fSetPointAlgorithm",
    "HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm",
    "HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm",
)


class MBCActionMap(BaseActionMap):
    """Pass validated baseline-MBC FMU actions to eta-ctrl in state-file order."""

    def __init__(self, state_config_actions: list[str]) -> None:
        super().__init__(state_config_actions)
        if set(state_config_actions) != set(BASELINE_MBC_ACTIONS):
            raise ValueError(
                f"HNHT/HNLT baseline MBC actions differ from the confirmed interface: {state_config_actions}"
            )
        high = np.array(
            [
                400.0 if "HeatPump1System_setSetPoint" in name else 100.0 if "fSetPoint" in name else 1.0
                for name in state_config_actions
            ],
            dtype=np.float32,
        )
        self._action_space = spaces.Box(
            low=np.zeros(len(state_config_actions), dtype=np.float32),
            high=high,
            dtype=np.float32,
        )

    @property
    def action_space(self) -> Space:
        return self._action_space

    def map_action(self, actions: np.ndarray) -> np.ndarray:
        values = np.asarray(actions, dtype=np.float64)
        if values.shape != self._action_space.shape:
            raise ValueError(f"Expected action shape {self._action_space.shape}, got {values.shape}.")
        if not np.all(np.isfinite(values)):
            raise ValueError("MBC actions must be finite.")
        if np.any(values < self._action_space.low) or np.any(values > self._action_space.high):
            raise ValueError(f"MBC actions are outside the confirmed FMU bounds: {values}.")
        return values


class MBCComponentActionAdapter:
    """Translate cleared baseline-agent controls to component-specific FMU actions."""

    HNHT_SETPOINTS_C: ClassVar[dict[bool, float]] = {False: 59.0, True: 74.0}
    OCTM_SETPOINTS_C: ClassVar[dict[bool, float]] = {False: 40.0, True: 34.0}
    HEX1_SETPOINTS_C: ClassVar[dict[bool, float]] = {False: 44.0, True: 38.0}
    HP1_SETPOINT_K = 338.15
    HNHT_PRODUCERS = (
        "HNHT_CHP1System",
        "HNHT_CHP2System",
        "HNHT_CondensingBoilerSystem",
    )

    def __init__(self, state_config_actions: Sequence[str], *, boiler_dispatch_mode: str = "fixed_temperature") -> None:
        validate_boiler_dispatch_mode(boiler_dispatch_mode)
        if set(state_config_actions) != set(BASELINE_MBC_ACTIONS):
            raise ValueError("The component adapter requires exactly the baseline MBC action contract.")
        self.action_names = tuple(state_config_actions)
        self.boiler_dispatch_mode = boiler_dispatch_mode
        self.boiler_diagnostic: dict = {}

    def adapt(
        self,
        agent_actions: Mapping[str, float],
        observation: Mapping[str, float],
    ) -> np.ndarray:
        production_mode = observation.get("bProductionModeActivated", 0.0) >= 0.5
        mapped = dict.fromkeys(self.action_names, 0.0)

        for system in self.HNHT_PRODUCERS:
            status_name = f"{system}_control_bSetStatusOnAlgorithm"
            setpoint_name = f"{system}_setSetPoint_fSetPointAlgorithm"
            is_on = agent_actions.get(status_name, 0.0) >= 0.5
            mapped[status_name] = float(is_on)
            mapped[setpoint_name] = self.HNHT_SETPOINTS_C[production_mode] if is_on else 0.0

        boiler_status = "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"
        boiler_setpoint = "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"
        self.boiler_diagnostic = {"status": "fixed_temperature", "mapped_temperature_c": mapped[boiler_setpoint]}
        if self.boiler_dispatch_mode == "quantity_temperature" and mapped[boiler_status]:
            self.boiler_diagnostic = boiler_temperature(
                agent_actions.get(boiler_setpoint), self.HNHT_SETPOINTS_C[production_mode], observation
            )
            mapped[boiler_setpoint] = self.boiler_diagnostic["mapped_temperature_c"]
        elif self.boiler_dispatch_mode == "quantity_temperature":
            self.boiler_diagnostic["status"] = "off"

        self._copy_storage_actions(mapped, agent_actions, "HNHT_VSIStorageSystem")
        self._copy_storage_actions(mapped, agent_actions, "HNLT_HVFASystem")

        octm_status = "HNLT_OuterCapillaryTubeMats_control_bSetStatusOnAlgorithm"
        octm_setpoint = "HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm"
        octm_on = agent_actions.get(octm_status, 0.0) >= 0.5
        mapped[octm_status] = float(octm_on)
        mapped[octm_setpoint] = self.OCTM_SETPOINTS_C[production_mode] if octm_on else 0.0

        hex_status = "HNHT_HNLT_HeatExchanger1System_control_bSetStatusOnAlgorithm"
        hex_setpoint = "HNHT_HNLT_HeatExchanger1System_setSetPoint_fSetPointAlgorithm"
        hex_on = agent_actions.get(hex_status, 0.0) >= 0.5
        mapped[hex_status] = float(hex_on)
        mapped[hex_setpoint] = self.HEX1_SETPOINTS_C[production_mode] if hex_on else 0.0

        hp_status = "HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm"
        hp_setpoint = "HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"
        hp_on = agent_actions.get(hp_status, 0.0) >= 0.5
        mapped[hp_status] = float(hp_on)
        mapped[hp_setpoint] = self.HP1_SETPOINT_K if hp_on else 0.0

        return np.asarray([mapped[name] for name in self.action_names], dtype=np.float64)

    @staticmethod
    def _copy_storage_actions(
        mapped: dict[str, float],
        agent_actions: Mapping[str, float],
        system: str,
    ) -> None:
        status_name = f"{system}_control_bSetStatusOnAlgorithm"
        loading_name = f"{system}_localSetParameters_bLoadingAlgorithm"
        is_on = agent_actions.get(status_name, 0.0) >= 0.5
        mapped[status_name] = float(is_on)
        mapped[loading_name] = float(is_on and agent_actions.get(loading_name, 0.0) >= 0.5)
