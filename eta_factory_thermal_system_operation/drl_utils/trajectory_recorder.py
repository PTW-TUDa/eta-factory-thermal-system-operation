import json
import logging
import warnings
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


class TrajectoryRecorder:
    def __init__(self, save_path_traj: Path) -> None:
        """Initializes the TrajectoryRecorder."""

        self.save_path_traj = save_path_traj
        self.trajectory: list[tuple[np.ndarray, np.ndarray, float, np.ndarray]] = []
        self._last_obs: np.ndarray | None = None
        # Store the sorted observation keys (feature names)
        self._feature_names_obs: list[str] | None = None
        self._feature_names_saved: bool = False

    def record_step(self, action: np.ndarray, observation: dict[str, np.ndarray], reward: float) -> None:
        """Records a step in the trajectory.

        Args:
            action (np.ndarray): The action taken.
            observation (dict[str, np.ndarray]): The observation received.
            reward (float): The reward received.
        """
        recorded_observation = self._flatten_observation(observation)
        if self._last_obs is not None:
            self.trajectory.append(
                (
                    np.array(self._last_obs, copy=True),
                    action,
                    float(reward),
                    np.array(recorded_observation, copy=True),
                )
            )
        # Update last observation for next step
        self._last_obs = np.array(recorded_observation, copy=True)

    def reset(self, file_name: str) -> None:
        """Resets the recorder for a new episode and saves the trajectory as NumPy if it exists."""

        if len(self.trajectory) > 0:
            # Stack into arrays (T, obs_dim), (T, act_dim), (T,), (T, obs_dim)
            states = np.stack([t[0] for t in self.trajectory])
            actions = np.stack([np.atleast_1d(t[1]) for t in self.trajectory])
            rewards = np.asarray([t[2] for t in self.trajectory], dtype=float)
            next_states = np.stack([t[3] for t in self.trajectory])

            # Save as .npz file
            np.savez(
                Path(self.save_path_traj, file_name),
                states=states,
                actions=actions,
                rewards=rewards,
                next_states=next_states,
            )

            # Clear for next episode
            self.trajectory.clear()

    def _flatten_observation(self, obs_dict: dict[str, np.ndarray]) -> np.ndarray:
        """Converts the observation dictionary to a flattened numpy array in a consistent order."""
        # Sorting by keys is crucial to guarantee the feature order is always the same.
        sorted_keys = sorted(obs_dict.keys())
        if self._feature_names_obs is not None and self._feature_names_obs != sorted_keys:
            warnings.warn(
                "The order of observation keys has changed since the last call to _flatten_observation. "
                "This may lead to inconsistent feature ordering.",
                stacklevel=2,
            )
        # Cache the feature names (and update if they change)
        # Cache the feature names and save them to a file once.
        if self._feature_names_obs is None or self._feature_names_obs != sorted_keys:
            self._feature_names_obs = sorted_keys
            if not self._feature_names_saved:
                self._save_feature_names()

        # Concatenate arrays directly for better performance.
        return np.concatenate([obs_dict[key] for key in sorted_keys]).astype(np.float32)

    def _save_feature_names(self) -> None:
        """Saves the observation feature names to a JSON file in the results directory."""
        if not self._feature_names_obs:
            return

        try:
            file_name = "obs_feature_names.json"
            file_path = Path(self.save_path_traj / file_name)

            with file_path.open("w") as f:
                json.dump(self._feature_names_obs, f, indent=4)
            self._feature_names_saved = True
            logger.info("Saved observation feature names to %s", file_path)
        except Exception as e:
            logger.error("Failed to save feature names: %s", e)
