from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any, TypeAlias

import numpy as np

logger = logging.getLogger(__name__)

TRAJECTORY_FORMAT_VERSION = "v0.1"
OBSERVATION_PREFIX = "observations::"
NEXT_OBSERVATION_PREFIX = "next_observations::"

Observation: TypeAlias = dict[str, np.ndarray]
Transition: TypeAlias = tuple[Observation, np.ndarray, float, Observation, bool, bool]


class TrajectoryRecorder:
    """Record complete, episode-local transitions in an inspectable NPZ format.

    ``trajectory`` contains one tuple per environment step with the layout
    ``(observation, action, reward, next_observation, terminated, truncated)``.
    Observations remain dictionaries so state-variable names are preserved in
    the NPZ file instead of relying on an implicit flattened column order.

    Parameters
    ----------
    save_path_traj:
        Directory in which episode NPZ files are written.
    metadata:
        Dataset context which is required for later interpretation, for
        example the name of the action map used while recording.
    """

    def __init__(self, save_path_traj: Path, metadata: Mapping[str, Any] | None = None) -> None:
        self.save_path_traj: Path = Path(save_path_traj)
        self.metadata: dict[str, Any] = dict(metadata or {})
        self.trajectory: list[Transition] = []

    def record_transition(
        self,
        observation: Mapping[str, Any],
        action: np.ndarray | int,
        reward: float,
        next_observation: Mapping[str, Any],
        terminated: bool,
        truncated: bool,
    ) -> None:
        """Append one aligned ``(s, a, r, s', terminated, truncated)`` transition."""
        if observation.keys() != next_observation.keys():
            raise ValueError("Observation keys must match next-observation keys.")

        self.trajectory.append(
            (
                self._copy_observation(observation),
                np.array(action, copy=True),
                float(reward),
                self._copy_observation(next_observation),
                bool(terminated),
                bool(truncated),
            )
        )

    def reset(self, file_name: str | Path) -> None:
        """Save the completed episode, then clear all recorded transitions."""
        if not self.trajectory:
            return

        observation_keys = sorted(self.trajectory[0][0])
        file_metadata = {
            **self.metadata,
            "format_version": TRAJECTORY_FORMAT_VERSION,
            "observation_keys": observation_keys,
        }
        arrays: dict[str, np.ndarray] = {
            "actions": np.stack([np.atleast_1d(transition[1]) for transition in self.trajectory]),
            "rewards": np.asarray([transition[2] for transition in self.trajectory], dtype=np.float32),
            "terminated": np.asarray([transition[4] for transition in self.trajectory], dtype=bool),
            "truncated": np.asarray([transition[5] for transition in self.trajectory], dtype=bool),
            "metadata": np.asarray(json.dumps(file_metadata)),
        }
        for key in observation_keys:
            arrays[f"{OBSERVATION_PREFIX}{key}"] = np.stack([transition[0][key] for transition in self.trajectory])
            arrays[f"{NEXT_OBSERVATION_PREFIX}{key}"] = np.stack([transition[3][key] for transition in self.trajectory])

        save_path = self.save_path_traj / file_name
        np.savez_compressed(save_path, **arrays)
        logger.info("Saved %s transitions to %s", len(self.trajectory), save_path)
        self.trajectory.clear()

    @staticmethod
    def _copy_observation(observation: Mapping[str, Any]) -> Observation:
        """Copy state values and normalize scalars to one-dimensional arrays."""
        return {key: np.atleast_1d(np.array(value, copy=True)) for key, value in observation.items()}
