from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import torch
from torch.utils.data import Dataset

from eta_factory_thermal_system_operation.utils.rl_utils.trajectory_recorder import (
    NEXT_OBSERVATION_PREFIX,
    OBSERVATION_PREFIX,
    TRAJECTORY_FORMAT_VERSION,
)

DATASET_SCHEMA_VERSION = "v0.1"


class ActionConverter(Protocol):
    """Convert one recorder action into the canonical discrete action ID.

    The converter is source-specific because a trajectory may store a direct
    agent command, a multi-discrete command, or—as for the automatic HNHT
    controller—no explicit command at all. In the latter case the executed
    action must be inferred from measured component values after the step.
    """

    def __call__(
        self,
        recorded_action: np.ndarray,
        source_action_map: str,
        realized_next_state: Mapping[str, np.ndarray],
    ) -> int:
        """Return the canonical action ID for one transition.

        Args:
            recorded_action: Action array stored by the trajectory recorder for
                the current transition. It may be empty for a controller whose
                commands are not exposed through the agent action interface.
            source_action_map: Name of the action representation stored in the
                trajectory metadata, such as ``"multi_discrete"``.
            realized_next_state: All named values recorded after applying the
                action. These values are not the policy's selected observation
                subset; they include the component status, selected setpoints,
                and storage direction needed to reconstruct the command.

        Returns:
            Integer action ID in the target dataset's canonical action space.
        """

        ...


@dataclass(frozen=True)
class NormalizationStats:
    """Store feature-wise mean and standard deviation for IQL observations.

    Statistics are fitted on the transitions used for training and persisted
    inside the checkpoint. Using this object during both batch construction and
    inference prevents accidental preprocessing differences between offline
    training and ETA Ctrl simulation.
    """

    mean: np.ndarray
    std: np.ndarray

    def __post_init__(self) -> None:
        """Canonicalize dtype/shape and reject unusable normalization values."""

        mean = np.asarray(self.mean, dtype=np.float32)
        std = np.asarray(self.std, dtype=np.float32)
        if mean.ndim != 1 or std.shape != mean.shape:
            raise ValueError(f"Normalization arrays must be matching vectors, got {mean.shape} and {std.shape}.")
        if not np.all(np.isfinite(mean)) or not np.all(np.isfinite(std)) or np.any(std <= 0):
            raise ValueError("Normalization statistics must be finite and standard deviations must be positive.")
        object.__setattr__(self, "mean", mean)
        object.__setattr__(self, "std", std)

    def normalize(self, observations: np.ndarray) -> np.ndarray:
        """Standardize observations using checkpointed feature statistics.

        The final axis must follow the same feature order used to fit ``mean``
        and ``std``. Leading dimensions, normally the batch axis, are preserved.
        """

        return (np.asarray(observations, dtype=np.float32) - self.mean) / self.std

    def to_dict(self) -> dict[str, list[float]]:
        """Convert NumPy arrays to lists accepted by the checkpoint payload."""

        return {"mean": self.mean.tolist(), "std": self.std.tolist()}

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> NormalizationStats:
        """Reconstruct normalization arrays from a serialized checkpoint value."""

        return cls(mean=np.asarray(values["mean"], dtype=np.float32), std=np.asarray(values["std"], dtype=np.float32))


@dataclass(frozen=True)
class OfflineDataset:
    """Represent the validated, source-independent offline transition schema.

    Every row describes ``(s, a, r, s_next, terminated, truncated)`` and carries
    an episode ID plus within-episode timestep. Simulation and future historical
    real-world adapters must both emit this schema so the trainer remains
    independent of how transitions were collected.
    """

    observations: np.ndarray
    actions: np.ndarray
    rewards: np.ndarray
    next_observations: np.ndarray
    terminated: np.ndarray
    truncated: np.ndarray
    episode_id: np.ndarray
    timestep: np.ndarray
    metadata: dict[str, Any]

    def __post_init__(self) -> None:
        """Canonicalize transition dtypes and validate the complete dataset."""

        object.__setattr__(self, "observations", np.asarray(self.observations, dtype=np.float32))
        object.__setattr__(self, "actions", np.asarray(self.actions, dtype=np.int64).reshape(-1))
        object.__setattr__(self, "rewards", np.asarray(self.rewards, dtype=np.float32).reshape(-1))
        object.__setattr__(self, "next_observations", np.asarray(self.next_observations, dtype=np.float32))
        object.__setattr__(self, "terminated", np.asarray(self.terminated, dtype=bool).reshape(-1))
        object.__setattr__(self, "truncated", np.asarray(self.truncated, dtype=bool).reshape(-1))
        object.__setattr__(self, "episode_id", np.asarray(self.episode_id, dtype=np.int64).reshape(-1))
        object.__setattr__(self, "timestep", np.asarray(self.timestep, dtype=np.int64).reshape(-1))
        object.__setattr__(self, "metadata", dict(self.metadata))
        self.validate()

    @property
    def n_transitions(self) -> int:
        """Return the common row count of all transition arrays."""

        return int(self.rewards.size)

    @property
    def observation_names(self) -> tuple[str, ...]:
        """Return feature names in the exact flattening and inference order."""

        return tuple(self.metadata["observation_names"])

    @property
    def observation_dim(self) -> int:
        """Return the flattened number of scalar observation features."""

        return int(self.observations.shape[1])

    @property
    def episode_ids(self) -> np.ndarray:
        """Return sorted unique episode identifiers represented in the dataset."""

        return np.unique(self.episode_id)

    def validate(self) -> None:
        """Fail fast when arrays or metadata violate the canonical contract.

        Validation covers schema version, shapes, lengths, numerical finiteness,
        the configured discrete action interface, mutually exclusive terminal flags, and
        contiguous timesteps within every episode.
        """

        if self.metadata.get("schema_version") != DATASET_SCHEMA_VERSION:
            raise ValueError(f"Unsupported offline dataset schema: {self.metadata.get('schema_version')!r}.")
        if self.observations.ndim != 2 or self.next_observations.shape != self.observations.shape:
            raise ValueError(
                "Observations and next observations must be matching two-dimensional arrays, "
                f"got {self.observations.shape} and {self.next_observations.shape}."
            )
        lengths = {
            self.n_transitions,
            self.observations.shape[0],
            self.next_observations.shape[0],
            self.actions.size,
            self.terminated.size,
            self.truncated.size,
            self.episode_id.size,
            self.timestep.size,
        }
        if len(lengths) != 1 or self.n_transitions == 0:
            raise ValueError(f"Canonical transition arrays must have one non-zero length, got {sorted(lengths)}.")
        if len(self.observation_names) != self.observation_dim:
            raise ValueError(
                f"Metadata defines {len(self.observation_names)} observations but arrays have "
                f"{self.observation_dim} columns."
            )
        if len(set(self.observation_names)) != len(self.observation_names):
            raise ValueError("Observation names must be unique.")
        if not np.all(np.isfinite(self.observations)) or not np.all(np.isfinite(self.next_observations)):
            raise ValueError("Observations contain NaN or infinity.")
        if not np.all(np.isfinite(self.rewards)):
            raise ValueError("Rewards contain NaN or infinity.")
        if np.any((self.actions < 0) | (self.actions >= 81)):
            raise ValueError("Canonical IQL actions must be integers in [0, 80].")
        if np.any(self.terminated & self.truncated):
            raise ValueError("A transition cannot be both terminated and truncated.")
        if np.any(self.episode_id < 0) or np.any(self.timestep < 0):
            raise ValueError("Episode IDs and timesteps must be non-negative.")
        for episode in self.episode_ids:
            episode_timesteps = self.timestep[self.episode_id == episode]
            np.testing.assert_array_equal(
                episode_timesteps,
                np.arange(episode_timesteps.size, dtype=np.int64),
                err_msg=f"Timesteps for episode {episode} are not contiguous from zero.",
            )

    def save(self, path: Path) -> Path:
        """Write the canonical arrays and JSON metadata as compressed NPZ."""

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            observations=self.observations,
            actions=self.actions,
            rewards=self.rewards,
            next_observations=self.next_observations,
            terminated=self.terminated,
            truncated=self.truncated,
            episode_id=self.episode_id,
            timestep=self.timestep,
            metadata=np.asarray(json.dumps(self.metadata, sort_keys=True)),
        )
        return path

    @classmethod
    def load(cls, path: Path) -> OfflineDataset:
        """Load a canonical NPZ without pickle and re-run all validation."""

        with np.load(Path(path), allow_pickle=False) as data:
            required = {
                "observations",
                "actions",
                "rewards",
                "next_observations",
                "terminated",
                "truncated",
                "episode_id",
                "timestep",
                "metadata",
            }
            missing = required - set(data.files)
            if missing:
                raise ValueError(f"Offline dataset is missing arrays: {sorted(missing)}")
            return cls(
                observations=data["observations"],
                actions=data["actions"],
                rewards=data["rewards"],
                next_observations=data["next_observations"],
                terminated=data["terminated"],
                truncated=data["truncated"],
                episode_id=data["episode_id"],
                timestep=data["timestep"],
                metadata=json.loads(str(data["metadata"].item())),
            )

    def select_episodes(self, episode_ids: Iterable[int]) -> OfflineDataset:
        """Create a validated subset containing complete requested episodes.

        Args:
            episode_ids: IDs to retain. Their order does not reorder rows.

        Returns:
            A new dataset containing every transition whose episode ID was
            requested.
        """

        selected = np.isin(self.episode_id, np.asarray(list(episode_ids), dtype=np.int64))
        if not np.any(selected):
            raise ValueError("Episode selection is empty.")
        return OfflineDataset(
            observations=self.observations[selected],
            actions=self.actions[selected],
            rewards=self.rewards[selected],
            next_observations=self.next_observations[selected],
            terminated=self.terminated[selected],
            truncated=self.truncated[selected],
            episode_id=self.episode_id[selected],
            timestep=self.timestep[selected],
            metadata=self.metadata,
        )

    def split_by_episode(
        self,
        *,
        validation_fraction: float,
        seed: int,
    ) -> tuple[OfflineDataset, OfflineDataset | None]:
        """Split complete episodes into training and held-out offline subsets.

        Individual transitions are never shuffled across the boundary. This
        prevents adjacent states from one rollout leaking into both subsets.
        A zero validation fraction returns the dataset and ``None``.

        Args:
            validation_fraction: Fraction of episode IDs assigned to the held-
                out subset. Rounding always leaves at least one training episode.
            seed: NumPy random seed used only to shuffle episode IDs.

        Returns:
            Training dataset and optional held-out dataset.
        """

        if validation_fraction == 0:
            return self, None
        if not 0 < validation_fraction < 1:
            raise ValueError("validation_fraction must be in [0, 1).")
        episode_ids = self.episode_ids.copy()
        if episode_ids.size < 2:
            raise ValueError("At least two episodes are required for a train/validation split.")
        rng = np.random.default_rng(seed)
        rng.shuffle(episode_ids)
        validation_count = max(1, round(episode_ids.size * validation_fraction))
        validation_count = min(validation_count, episode_ids.size - 1)
        validation_ids = episode_ids[:validation_count]
        training_ids = episode_ids[validation_count:]
        return self.select_episodes(training_ids), self.select_episodes(validation_ids)


class TorchTransitionDataset(Dataset[dict[str, torch.Tensor]]):
    """Materialize normalized canonical arrays as CPU Torch tensors.

    Sampling remains the responsibility of :class:`IQLTrainer`; this class only
    performs preprocessing once and provides aligned tensor indexing.
    """

    def __init__(self, dataset: OfflineDataset, normalization: NormalizationStats) -> None:
        """Normalize current/next observations and preserve transition dtypes.

        Both observation matrices become float tensors shaped
        ``(transitions, features)``. Actions remain integer IDs; rewards and
        termination flags gain a final singleton dimension expected by TorchRL.
        Truncation is deliberately absent because it does not stop IQL's value
        bootstrap.
        """

        self.observations = torch.from_numpy(normalization.normalize(dataset.observations))
        self.next_observations = torch.from_numpy(normalization.normalize(dataset.next_observations))
        self.actions = torch.from_numpy(dataset.actions)
        self.rewards = torch.from_numpy(dataset.rewards).unsqueeze(-1)
        self.terminated = torch.from_numpy(dataset.terminated).unsqueeze(-1)

    def __len__(self) -> int:
        """Return the number of available offline transitions."""

        return int(self.actions.shape[0])

    def __getitem__(self, index: int) -> dict[str, torch.Tensor]:
        """Return one aligned transition using descriptive tensor keys.

        The returned dictionary is a convenient indexed view; training gathers
        batches directly from the materialized tensors for efficiency.
        """

        return {
            "observation": self.observations[index],
            "action": self.actions[index],
            "reward": self.rewards[index],
            "next_observation": self.next_observations[index],
            "terminated": self.terminated[index],
        }


def fit_normalization(observations: np.ndarray, *, minimum_std: float = 1e-6) -> NormalizationStats:
    """Fit stable feature-wise normalization to training observations.

    Constant or numerically near-constant features receive a standard deviation
    of one. They therefore remain centered without causing division by zero.

    Args:
        observations: Training-only matrix shaped ``(transitions, features)``.
        minimum_std: Values below this threshold are treated as constant.

    Returns:
        Feature-wise mean and safe standard deviation.
    """

    observations = np.asarray(observations, dtype=np.float32)
    if observations.ndim != 2 or observations.shape[0] == 0:
        raise ValueError(f"Expected a non-empty observation matrix, got {observations.shape}.")
    mean = observations.mean(axis=0, dtype=np.float64).astype(np.float32)
    std = observations.std(axis=0, dtype=np.float64).astype(np.float32)
    std[std < minimum_std] = 1.0
    return NormalizationStats(mean=mean, std=std)


def build_dataset_from_trajectory_files(
    trajectory_files: Sequence[Path],
    *,
    observation_names: Sequence[str],
    action_converter: ActionConverter,
    metadata: Mapping[str, Any],
) -> OfflineDataset:
    """Convert episode-local recorder files into one canonical offline dataset.

    Files are sorted deterministically and assigned contiguous episode IDs.
    Named observations are flattened in ``observation_names`` order, while the
    supplied source adapter maps each recorded action into the canonical integer
    action space. Every raw transition is retained.

    Args:
        trajectory_files: Recorder NPZ files, normally one file per completed
            episode. File ordering determines the generated episode IDs.
        observation_names: State-variable names and exact column order expected
            by the trained policy.
        action_converter: Source-specific callable receiving the recorded
            action, its action-map name, and the realized next state for each
            transition.
        metadata: Dataset provenance such as source type, sampling time, source
            interval, controller, action map, and reward-settings fingerprint.

    Returns:
        A validated dataset containing all transitions from all input files.

    Raises:
        FileNotFoundError: If no trajectory files are supplied.
        ValueError: If recorder metadata, observation names, shapes, or
            transition lengths are inconsistent.
    """
    files = sorted(Path(path) for path in trajectory_files)
    if not files:
        raise FileNotFoundError("No trajectory files were provided.")
    ordered_names = tuple(observation_names)
    if not ordered_names or len(set(ordered_names)) != len(ordered_names):
        raise ValueError("observation_names must be a non-empty sequence of unique names.")

    observations: list[np.ndarray] = []
    actions: list[np.ndarray] = []
    rewards: list[np.ndarray] = []
    next_observations: list[np.ndarray] = []
    terminated: list[np.ndarray] = []
    truncated: list[np.ndarray] = []
    episode_ids: list[np.ndarray] = []
    timesteps: list[np.ndarray] = []

    for episode_id, file_path in enumerate(files):
        with np.load(file_path, allow_pickle=False) as data:
            raw_metadata = json.loads(str(data["metadata"].item()))
            if raw_metadata.get("format_version") != TRAJECTORY_FORMAT_VERSION:
                raise ValueError(f"Unsupported trajectory format in {file_path}: {raw_metadata!r}")
            source_action_map = raw_metadata.get("action_map")
            if not isinstance(source_action_map, str):
                raise ValueError(f"Trajectory {file_path} has no action-map metadata.")
            raw_names = tuple(raw_metadata.get("observation_keys", []))
            missing = set(ordered_names) - set(raw_names)
            if missing:
                raise ValueError(f"Trajectory {file_path} is missing observations: {sorted(missing)}")

            current = _flatten_named_observations(data, OBSERVATION_PREFIX, ordered_names)
            following = _flatten_named_observations(data, NEXT_OBSERVATION_PREFIX, ordered_names)
            length = current.shape[0]
            if following.shape != current.shape:
                raise ValueError(f"Observation shapes differ in {file_path}: {current.shape} and {following.shape}.")
            file_rewards = np.asarray(data["rewards"], dtype=np.float32).reshape(-1)
            file_terminated = np.asarray(data["terminated"], dtype=bool).reshape(-1)
            file_truncated = np.asarray(data["truncated"], dtype=bool).reshape(-1)
            if not (length == file_rewards.size == file_terminated.size == file_truncated.size):
                raise ValueError(f"Transition array lengths differ in {file_path}.")

            realized_next = {name: data[f"{NEXT_OBSERVATION_PREFIX}{name}"] for name in raw_names}
            converted = [
                action_converter(
                    np.asarray(data["actions"][index]),
                    source_action_map,
                    {name: values[index] for name, values in realized_next.items()},
                )
                for index in range(length)
            ]
            observations.append(current)
            actions.append(np.asarray(converted, dtype=np.int64))
            rewards.append(file_rewards)
            next_observations.append(following)
            terminated.append(file_terminated)
            truncated.append(file_truncated)
            episode_ids.append(np.full(length, episode_id, dtype=np.int64))
            timesteps.append(np.arange(length, dtype=np.int64))

    canonical_metadata = {
        "schema_version": DATASET_SCHEMA_VERSION,
        "observation_names": list(ordered_names),
        **dict(metadata),
    }
    return OfflineDataset(
        observations=np.concatenate(observations),
        actions=np.concatenate(actions),
        rewards=np.concatenate(rewards),
        next_observations=np.concatenate(next_observations),
        terminated=np.concatenate(terminated),
        truncated=np.concatenate(truncated),
        episode_id=np.concatenate(episode_ids),
        timestep=np.concatenate(timesteps),
        metadata=canonical_metadata,
    )


def dataset_sha256(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Calculate a file fingerprint for dataset or checkpoint provenance.

    Args:
        path: File whose exact bytes should be identified.
        chunk_size: Number of bytes read at once. Chunked reading avoids loading
            a potentially large dataset or checkpoint fully into memory.

    Returns:
        The 64-character hexadecimal SHA-256 digest. Equal digests provide a
        practical check that two runs used byte-identical files.
    """

    digest = hashlib.sha256()
    with Path(path).open("rb") as file:
        while chunk := file.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _flatten_named_observations(
    data: Mapping[str, np.ndarray],
    prefix: str,
    observation_names: Sequence[str],
) -> np.ndarray:
    """Flatten named recorder arrays without losing feature order.

    Each recorder key has shape ``(transitions, *value_shape)``. This function
    flattens ``value_shape`` and concatenates features in ``observation_names``
    order, producing ``(transitions, flattened_features)``.
    """

    columns: list[np.ndarray] = []
    length: int | None = None
    for name in observation_names:
        values = np.asarray(data[f"{prefix}{name}"], dtype=np.float32)
        if values.ndim == 0:
            raise ValueError(f"Observation '{name}' has no transition dimension.")
        if length is None:
            length = values.shape[0]
        elif values.shape[0] != length:
            raise ValueError(f"Observation '{name}' has {values.shape[0]} rows; expected {length}.")
        columns.append(values.reshape(values.shape[0], -1))
    return np.concatenate(columns, axis=1)
