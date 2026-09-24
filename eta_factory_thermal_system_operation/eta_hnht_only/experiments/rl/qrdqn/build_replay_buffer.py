from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from eta_ctrl.envs import StateConfig
from gymnasium import spaces
from stable_baselines3.common.buffers import DictReplayBuffer
from stable_baselines3.common.save_util import save_to_pkl

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils import action_maps
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import BaseActionMap
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.replay_buffer_initialization import (
    load_npz_trajectories_into_replay_buffer,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

DATASET_DIRECTORY = HNHT_ROOT / "results" / "qrdqn_automatic_dataset"
REPLAY_BUFFER_PATH = DATASET_DIRECTORY / "qrdqn_replay_buffer.pkl"
CONFIG_PATH = HNHT_ROOT / "experiments" / "rl" / "qrdqn" / "config.json"
logger = logging.getLogger(__name__)


def create_replay_buffer(config_path: Path) -> tuple[DictReplayBuffer, str]:
    """Create the configured empty buffer without initializing EtaCtrl or an FMU."""
    with config_path.open(encoding="utf-8") as file:
        config: dict[str, Any] = json.load(file)

    state_file_relpath = config["paths"]["state_file_relpath"]
    state_config = StateConfig.from_file(HNHT_ROOT, state_file_relpath)
    observation_space = state_config.continuous_observation_space()
    if not isinstance(observation_space, spaces.Dict):
        raise TypeError("QR-DQN requires a Dict observation space.")

    target_action_map = config["settings"]["environment"]["action_space_map"]
    action_map_class = getattr(action_maps, target_action_map, None)
    if not isinstance(action_map_class, type) or not issubclass(action_map_class, BaseActionMap):
        raise ValueError(f"Unknown target action map: {target_action_map}")
    action_space = action_map_class(state_config.actions).action_space

    replay_buffer = DictReplayBuffer(
        buffer_size=int(config["settings"]["agent"]["buffer_size"]),
        observation_space=observation_space,
        action_space=action_space,
        device="cpu",
        n_envs=int(config["settings"]["n_environments"]),
    )
    return replay_buffer, target_action_map


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    trajectory_files = sorted(DATASET_DIRECTORY.glob("*trajectory.npz"))
    if not trajectory_files:
        raise FileNotFoundError(f"No trajectory files found in {DATASET_DIRECTORY}")

    replay_buffer, target_action_map = create_replay_buffer(CONFIG_PATH)
    loaded_count = load_npz_trajectories_into_replay_buffer(
        replay_buffer,
        trajectory_files,
        target_action_map=target_action_map,
    )
    save_to_pkl(REPLAY_BUFFER_PATH, replay_buffer)

    logger.info("Saved %s transitions to %s", loaded_count, REPLAY_BUFFER_PATH)


if __name__ == "__main__":
    main()
