from __future__ import annotations

from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.eta_hnht_only.controller.mbc_controller import (
    MBCController as HNHTOnlyMBCController,
)


class MBCController(HNHTOnlyMBCController):
    """Reuse the corrected EFTSO MBC loop for independent HNHT and HNLT markets."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.component_action_adapter = MBCComponentActionAdapter(self.action_names)
        self._latest_observation: dict[str, float] = {}

    def control_rules(self, observation: np.ndarray | dict[str, object]) -> np.ndarray:
        self._latest_observation = self._observation_to_dict(observation)
        return super().control_rules(observation)

    def _to_mbc_action_vector(self, action: dict[str, float]) -> np.ndarray:
        return self.component_action_adapter.adapt(action, self._latest_observation)
