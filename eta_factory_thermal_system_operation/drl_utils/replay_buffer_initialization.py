from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
from eta_ctrl.core import EtaCtrl
from stable_baselines3.common.buffers import DictReplayBuffer
from stable_baselines3.common.off_policy_algorithm import OffPolicyAlgorithm

from eta_factory_thermal_system_operation.drl_utils.trajectory_recorder import (
    NEXT_OBSERVATION_PREFIX,
    OBSERVATION_PREFIX,
    TRAJECTORY_FORMAT_VERSION,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import ActionMapConverter

logger = logging.getLogger(__name__)


def load_npz_trajectories_into_replay_buffer(
    replay_buffer: DictReplayBuffer,
    trajectory_files: Iterable[Path],
    *,
    target_action_map: str,
) -> int:
    """Select target observations, convert actions, and fill an SB3 replay buffer."""
    files = sorted(Path(path) for path in trajectory_files)
    if not files:
        raise FileNotFoundError("No trajectory NPZ files were provided.")

    observation_batches: dict[str, list[np.ndarray]] = {key: [] for key in replay_buffer.observations}
    next_observation_batches: dict[str, list[np.ndarray]] = {key: [] for key in replay_buffer.observations}
    action_batches: list[np.ndarray] = []
    reward_batches: list[np.ndarray] = []
    terminated_batches: list[np.ndarray] = []
    truncated_batches: list[np.ndarray] = []

    for file_path in files:
        with np.load(file_path, allow_pickle=False) as data:
            metadata = json.loads(str(data["metadata"].item()))
            if metadata.get("format_version") != TRAJECTORY_FORMAT_VERSION:
                raise ValueError(f"Unsupported trajectory format in {file_path}: {metadata}")
            source_action_map = metadata.get("action_map")
            if not isinstance(source_action_map, str):
                raise ValueError(f"Trajectory {file_path} has no valid 'action_map' metadata.")

            recorded_keys = set(metadata.get("observation_keys", []))
            expected_keys = set(replay_buffer.observations)
            if not expected_keys.issubset(recorded_keys):
                raise ValueError(
                    f"Trajectory {file_path} does not contain all replay-buffer observations. "
                    f"Missing: {sorted(expected_keys - recorded_keys)}"
                )

            for key in expected_keys:
                observations = data[f"{OBSERVATION_PREFIX}{key}"]
                next_observations = data[f"{NEXT_OBSERVATION_PREFIX}{key}"]
                expected_shape = replay_buffer.observations[key].shape[2:]
                if observations.shape[1:] != expected_shape or next_observations.shape[1:] != expected_shape:
                    raise ValueError(
                        f"Observation '{key}' in {file_path} has shape {observations.shape[1:]}; "
                        f"expected {expected_shape}."
                    )
                observation_batches[key].append(observations)
                next_observation_batches[key].append(next_observations)

            recorded_actions = data["actions"]
            recorded_next_observations = {key: data[f"{NEXT_OBSERVATION_PREFIX}{key}"] for key in recorded_keys}
            converted_actions = []
            for index, recorded_action in enumerate(recorded_actions):
                realized_state = {key: values[index] for key, values in recorded_next_observations.items()}
                converted_action = ActionMapConverter.convert(
                    recorded_action,
                    source_action_map=source_action_map,
                    target_action_map=target_action_map,
                    realized_state=realized_state,
                )
                converted_actions.append(np.atleast_1d(converted_action))
            action_batches.append(np.stack(converted_actions))
            reward_batches.append(data["rewards"])
            terminated_batches.append(data["terminated"])
            truncated_batches.append(data["truncated"])

    observations_all = {key: np.concatenate(batches) for key, batches in observation_batches.items()}
    next_observations_all = {key: np.concatenate(batches) for key, batches in next_observation_batches.items()}
    actions_all = np.concatenate(action_batches).reshape(-1, replay_buffer.action_dim)
    rewards_all = np.concatenate(reward_batches)
    terminated_all = np.concatenate(terminated_batches)
    truncated_all = np.concatenate(truncated_batches)

    transition_count = len(rewards_all)
    usable_count = transition_count - transition_count % replay_buffer.n_envs
    if usable_count == 0:
        raise ValueError(
            f"The dataset has {transition_count} transitions but the replay buffer requires batches of "
            f"n_envs={replay_buffer.n_envs}."
        )
    if usable_count != transition_count:
        logger.warning(
            "Ignoring %s trailing transitions to fill replay-buffer batches for n_envs=%s.",
            transition_count - usable_count,
            replay_buffer.n_envs,
        )

    for start in range(0, usable_count, replay_buffer.n_envs):
        end = start + replay_buffer.n_envs
        done = np.logical_or(terminated_all[start:end], truncated_all[start:end])
        infos = [{"TimeLimit.truncated": bool(value)} for value in truncated_all[start:end]]
        replay_buffer.add(
            {key: values[start:end] for key, values in observations_all.items()},
            {key: values[start:end] for key, values in next_observations_all.items()},
            actions_all[start:end],
            rewards_all[start:end],
            done,
            infos,
        )

    logger.info("Loaded %s transitions from %s trajectory files.", usable_count, len(files))
    return usable_count


class ReplayBufferInitEtaCtrl(EtaCtrl):
    """EtaCtrl training variant that loads an SB3 replay buffer after model initialization.

    Evaluation should use the regular :class:`EtaCtrl`: inference requires the
    saved model and normalization statistics, but not its training experiences.
    """

    def __init__(self, *args: Any, replay_buffer_path: Path, **kwargs: Any) -> None:
        self.replay_buffer_path = Path(replay_buffer_path)
        super().__init__(*args, **kwargs)

    def _prepare_model(self, *, reset: bool = False) -> None:
        super()._prepare_model(reset=reset)
        if not isinstance(self.model, OffPolicyAlgorithm):
            raise TypeError("Replay-buffer initialization is only supported for SB3 off-policy algorithms.")
        if not self.replay_buffer_path.is_file():
            raise FileNotFoundError(f"Replay buffer not found: {self.replay_buffer_path}")

        self.model.load_replay_buffer(self.replay_buffer_path)
        if self.model.replay_buffer.n_envs != self.environments.num_envs:
            raise ValueError(
                f"Replay buffer uses n_envs={self.model.replay_buffer.n_envs}, "
                f"but training uses n_envs={self.environments.num_envs}."
            )
