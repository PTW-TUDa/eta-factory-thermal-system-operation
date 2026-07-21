from __future__ import annotations

from typing import Any, ClassVar

from gymnasium import Env
from gymnasium.wrappers import FrameStackObservation

from eta_factory_thermal_system_operation.eta_hnht_only.environment.eta_hnht_only_live import (
    HeatingNetworkHighTemperatureLive,
)
from eta_factory_thermal_system_operation.eta_hnht_only.environment.eta_hnht_only_sim import (
    HeatingNetworkHighTemperature,
)


class _FrameStackedHeatingNetworkHighTemperature(FrameStackObservation):
    """Shared frame-stacking wrapper for HNHT environments.

    Stacking is applied before ETA Ctrl vectorizes and normalizes the
    environments. At reset, Gymnasium repeats the first observation across the
    complete stack instead of inserting artificial zero observations.
    """

    environment_class: ClassVar[type[Env]]

    def __init__(self, *args: Any, frame_stack_size: int = 4, **kwargs: Any) -> None:
        environment = self.environment_class(*args, **kwargs)
        super().__init__(environment, stack_size=frame_stack_size, padding_type="reset")

    @classmethod
    def get_info(cls) -> tuple[str, str]:
        """Return the metadata expected by ETA Ctrl's run configuration."""
        return cls.environment_class.get_info()  # type: ignore[attr-defined, no-any-return]


class FrameStackedHeatingNetworkHighTemperatureSim(_FrameStackedHeatingNetworkHighTemperature):
    """Frame-stacked HNHT simulation environment."""

    environment_class = HeatingNetworkHighTemperature


class FrameStackedHeatingNetworkHighTemperatureLive(_FrameStackedHeatingNetworkHighTemperature):
    """Frame-stacked HNHT live environment."""

    environment_class = HeatingNetworkHighTemperatureLive
