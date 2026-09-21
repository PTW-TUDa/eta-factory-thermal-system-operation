from __future__ import annotations

import numpy as np
from gymnasium import Env, spaces

from eta_factory_thermal_system_operation.eta_hnht_only.environment.frame_stack import (
    FrameStackedHeatingNetworkHighTemperatureSim,
)


class DummyHNHTEnvironment(Env):
    action_space = spaces.MultiDiscrete([3, 3])
    observation_space = spaces.Dict({"temperature": spaces.Box(low=-100.0, high=100.0, shape=(1,), dtype=np.float32)})

    def __init__(self, *args, **kwargs) -> None:
        self.temperature = 42.0

    @classmethod
    def get_info(cls) -> tuple[str, str]:
        return "test", "Dummy HNHT environment"

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        super().reset(seed=seed)
        self.temperature = 42.0
        return {"temperature": np.array([self.temperature], dtype=np.float32)}, {}

    def step(self, action):
        self.temperature += 1
        observation = {"temperature": np.array([self.temperature], dtype=np.float32)}
        return observation, 0.0, False, False, {}

    def action_masks(self) -> np.ndarray:
        return np.array([True, True, False, True, False, True])


def test_frame_stack_repeats_reset_observation_and_shifts_history(monkeypatch) -> None:
    monkeypatch.setattr(FrameStackedHeatingNetworkHighTemperatureSim, "environment_class", DummyHNHTEnvironment)
    environment = FrameStackedHeatingNetworkHighTemperatureSim(frame_stack_size=4)

    reset_observation, _ = environment.reset()
    np.testing.assert_array_equal(
        reset_observation["temperature"],
        np.array([[42.0], [42.0], [42.0], [42.0]], dtype=np.float32),
    )

    next_observation, *_ = environment.step(np.array([0, 0]))
    np.testing.assert_array_equal(
        next_observation["temperature"],
        np.array([[42.0], [42.0], [42.0], [43.0]], dtype=np.float32),
    )
    np.testing.assert_array_equal(
        environment.get_wrapper_attr("action_masks")(),
        np.array([True, True, False, True, False, True]),
    )
