from __future__ import annotations

from pathlib import Path

import numpy as np
from gymnasium import spaces
from stable_baselines3.common.buffers import DictReplayBuffer

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.replay_buffer_initialization import (
    load_npz_trajectories_into_replay_buffer,
)
from eta_factory_thermal_system_operation.utils.rl_utils.trajectory_recorder import TrajectoryRecorder


def _automatic_state(
    temperature: float,
    *,
    chp1: tuple[int, float],
    chp2: tuple[int, float],
    boiler: tuple[int, float],
    vsi: tuple[int, int],
) -> dict[str, np.ndarray]:
    return {
        "temperature": np.array([temperature], dtype=np.float32),
        "HNHT_CHP1System_CHP_bStatusOn": np.array([chp1[0]]),
        "HNHT_CHP1System_selectSetPoint_fSetPoint": np.array([chp1[1]]),
        "HNHT_CHP2System_CHP_bStatusOn": np.array([chp2[0]]),
        "HNHT_CHP2System_selectSetPoint_fSetPoint": np.array([chp2[1]]),
        "HNHT_CondensingBoilerSystem_controlState_bStatusOn": np.array([boiler[0]]),
        "HNHT_CondensingBoilerSystem_selectSetPoint_fSetPoint": np.array([boiler[1]]),
        "HNHT_VSIStorageSystem_controlState_bStatusOn": np.array([vsi[0]]),
        "HNHT_VSIStorageSystem_localState_bLoading": np.array([vsi[1]]),
    }


def test_npz_trajectory_round_trip_into_dict_replay_buffer(monkeypatch) -> None:
    saved_arrays: dict[str, np.ndarray] = {}

    def capture_npz(_path: Path, **arrays: np.ndarray) -> None:
        saved_arrays.update(arrays)

    class InMemoryNpz(dict):
        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            return None

    monkeypatch.setattr(np, "savez_compressed", capture_npz)
    monkeypatch.setattr(np, "load", lambda *_args, **_kwargs: InMemoryNpz(saved_arrays))

    state_0 = _automatic_state(50.0, chp1=(0, 0), chp2=(0, 0), boiler=(0, 0), vsi=(0, 0))
    state_1 = _automatic_state(51.0, chp1=(1, 59), chp2=(1, 74), boiler=(0, 0), vsi=(1, 1))
    state_2 = _automatic_state(52.0, chp1=(0, 0), chp2=(0, 0), boiler=(0, 0), vsi=(0, 0))

    recorder = TrajectoryRecorder(Path("unused"), metadata={"action_map": "AutomaticActionMap"})
    recorder.record_transition(
        observation=state_0,
        action=np.array([]),
        reward=-1.0,
        next_observation=state_1,
        terminated=False,
        truncated=False,
    )
    recorder.record_transition(
        observation=state_1,
        action=np.array([]),
        reward=-2.0,
        next_observation=state_2,
        terminated=False,
        truncated=True,
    )
    recorder.reset("episode.npz")

    replay_buffer = DictReplayBuffer(
        buffer_size=10,
        observation_space=spaces.Dict(
            {"temperature": spaces.Box(low=-100.0, high=100.0, shape=(1,), dtype=np.float32)}
        ),
        action_space=spaces.Discrete(81),
        device="cpu",
        n_envs=2,
    )
    loaded_count = load_npz_trajectories_into_replay_buffer(
        replay_buffer,
        [Path("episode.npz")],
        target_action_map="DRLAgentDiscreteActionMap",
    )

    assert loaded_count == 2
    assert replay_buffer.size() == 1
    np.testing.assert_array_equal(replay_buffer.actions[0, :, 0], np.array([47, 1]))
    np.testing.assert_array_equal(replay_buffer.dones[0], np.array([0.0, 1.0]))
    np.testing.assert_array_equal(replay_buffer.timeouts[0], np.array([0.0, 1.0]))
