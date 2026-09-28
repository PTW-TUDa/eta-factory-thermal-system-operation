"""Load trajectories using the HNHT action-map conventions."""

from collections.abc import Iterable
from pathlib import Path

from stable_baselines3.common.buffers import DictReplayBuffer

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import ActionMapConverter
from eta_factory_thermal_system_operation.utils.rl_utils.replay_buffer_initialization import (
    load_npz_trajectories_into_replay_buffer as load_trajectories,
)


def load_npz_trajectories_into_replay_buffer(
    replay_buffer: DictReplayBuffer,
    trajectory_files: Iterable[Path],
    *,
    target_action_map: str,
) -> int:
    """Convert HNHT actions and insert recorded transitions into a replay buffer."""
    return load_trajectories(
        replay_buffer,
        trajectory_files,
        target_action_map=target_action_map,
        action_converter=ActionMapConverter.convert,
    )
