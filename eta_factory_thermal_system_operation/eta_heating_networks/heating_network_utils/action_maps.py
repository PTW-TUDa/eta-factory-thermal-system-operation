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
