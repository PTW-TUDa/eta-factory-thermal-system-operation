from __future__ import annotations

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.dreamer.environment import (
    DreamerObservationWrapper,
    extract_dreamer_action,
)


class DictObservationEnv(gym.Env):
    def __init__(self) -> None:
        self.observation_space = spaces.Dict(
            {
                "load": spaces.Box(-10.0, 10.0, shape=(1,), dtype=np.float64),
                "temperatures": spaces.Box(0.0, 100.0, shape=(2,), dtype=np.float64),
            }
        )
        self.action_space = spaces.Discrete(2)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        return {"load": np.array([3.0]), "temperatures": np.array([60.0, 50.0])}, {}

    def step(self, action):
        observation, info = self.reset()
        return observation, 0.0, False, False, info


def test_dreamer_observation_wrapper_flattens_to_float32_in_space_order() -> None:
    base_env = DictObservationEnv()
    env = DreamerObservationWrapper(base_env)

    observation, _info = env.reset()
    expected = spaces.flatten(
        base_env.observation_space,
        {"load": np.array([3.0]), "temperatures": np.array([60.0, 50.0])},
    ).astype(np.float32)

    assert env.observation_names == tuple(base_env.observation_space.spaces)
    assert env.observation_space == spaces.Box(
        low=np.array([-10.0, 0.0, 0.0], dtype=np.float32),
        high=np.array([10.0, 100.0, 100.0], dtype=np.float32),
        dtype=np.float32,
    )
    assert observation.dtype == np.float32
    np.testing.assert_array_equal(observation, expected)


def test_extract_dreamer_action_supports_discrete_and_box_outputs() -> None:
    discrete_space = spaces.Discrete(81)
    one_hot_action = np.zeros((1, 1, 81), dtype=np.float32)
    one_hot_action[..., 17] = 1.0

    assert extract_dreamer_action(np.array([[42]]), discrete_space) == 42
    assert extract_dreamer_action(one_hot_action, discrete_space) == 17

    box_space = spaces.Box(-1.0, 1.0, shape=(2,), dtype=np.float32)
    action = extract_dreamer_action(np.array([[[1.1, -0.5]]]), box_space)
    np.testing.assert_array_equal(action, np.array([1.0, -0.5], dtype=np.float32))
