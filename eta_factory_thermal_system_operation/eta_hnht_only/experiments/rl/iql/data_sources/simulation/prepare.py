from __future__ import annotations

import csv
import hashlib
import json
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.agents.offline_rl.common.dataset import (
    OfflineDataset,
    build_dataset_from_trajectory_files,
    dataset_sha256,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    ActionMapConverter,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

logger = logging.getLogger(__name__)


def read_agent_observation_names(path: Path) -> tuple[str, ...]:
    """Read the learned-policy feature order from an ETA Ctrl state CSV.

    Args:
        path: Semicolon-separated state-variable definition containing ``name``
            and ``is_agent_observation`` columns.

    Returns:
        Names marked as agent observations, preserving their CSV row order.

    Raises:
        ValueError: If the file defines no agent observations.
    """

    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file, delimiter=";")
        names = tuple(row["name"] for row in rows if row["is_agent_observation"].strip().lower() == "true")
    if not names:
        raise ValueError(f"No agent observations found in {path}.")
    return names


def prepare_simulation_dataset(
    *,
    source_dir: Path,
    output_path: Path,
    state_file: Path,
    source_controller: str = "automatic",
) -> OfflineDataset:
    """Convert raw simulation episodes into the canonical discrete-IQL dataset.

    Sampling time and source dates are read from the collection's single
    ``*_info.json`` file and recorded as provenance. This avoids manually
    repeating collection settings during conversion. Automatic actions are
    reconstructed from next-state component status, selected setpoint, and
    storage-direction fields, then encoded in the common ``Discrete(81)`` action
    map. Policy observations are selected in evaluation CSV order.

    Args:
        source_dir: Directory containing recorder files ending in
            ``trajectory.npz``.
        output_path: Destination for the consolidated canonical NPZ dataset.
        state_file: IQL simulation state-variable CSV. Its agent-observation
            rows define the learned policy's feature selection and order.
        source_controller: Human-readable controller name stored as provenance.

    Returns:
        The validated dataset that was also written to ``output_path``.
    """

    source_dir = Path(source_dir)
    trajectory_files = sorted(source_dir.glob("*trajectory.npz"))
    collection_info = read_collection_info(source_dir)
    settings = collection_info["settings"]
    environment_settings = settings["environment"]
    reward_settings_hash = calculate_reward_settings_hash(environment_settings["reward_settings"])

    def convert_action(
        recorded_action: np.ndarray,
        source_action_map: str,
        realized_next_state: Mapping[str, np.ndarray],
    ) -> int:
        """Convert one executed HNHT action to its ``Discrete(81)`` ID.

        ``recorded_action`` is the command stored for this transition. For the
        automatic controller it is empty because that controller does not use
        the agent action interface. ``realized_next_state`` contains every
        measured value after the command was applied, including component
        status, controller-selected setpoint, and storage direction.
        ``ActionMapConverter`` uses those values to reconstruct the automatic
        controller's CHP, boiler, and VSI commands.

        Args:
            recorded_action: Action stored in the source trajectory.
            source_action_map: Source representation named in trajectory
                metadata.
            realized_next_state: Named measurements at ``s_next``, including
                signals used only for executed-action reconstruction.

        Returns:
            Integer ID from 0 through 80 in the IQL action map.
        """

        converted = ActionMapConverter.convert(
            recorded_action,
            source_action_map=source_action_map,
            target_action_map=ActionMapConverter.DISCRETE,
            realized_state=realized_next_state,
        )
        return int(converted)

    dataset = build_dataset_from_trajectory_files(
        trajectory_files,
        observation_names=read_agent_observation_names(state_file),
        action_converter=convert_action,
        metadata={
            "action_map": ActionMapConverter.DISCRETE,
            "sampling_time_seconds": settings["sampling_time"],
            "source_type": "simulation",
            "source_controller": source_controller,
            "source_interval": {
                "begin": settings["scenario_time_begin"],
                "end": settings["scenario_time_end"],
            },
            "reward_config_digest": reward_settings_hash,
        },
    )
    dataset.save(output_path)
    logger.info(
        "Saved %s transitions from %s episodes to %s (sha256=%s).",
        dataset.n_transitions,
        dataset.episode_ids.size,
        output_path,
        dataset_sha256(output_path),
    )
    return dataset


def read_collection_info(source_dir: Path) -> dict[str, Any]:
    """Load and validate provenance written by the ETA Ctrl collection run.

    Args:
        source_dir: Directory containing trajectories and one ``*_info.json``.

    Returns:
        Parsed collection information with the settings required for dataset
        metadata.

    Raises:
        FileNotFoundError: If the directory has no ``*_info.json``.
        ValueError: If multiple info files exist or required settings are
            missing.
    """

    info_files = sorted(Path(source_dir).glob("*_info.json"))
    if not info_files:
        raise FileNotFoundError(f"No *_info.json found in trajectory source directory: {source_dir}")
    if len(info_files) > 1:
        raise ValueError(f"Expected one *_info.json in {source_dir}, found: {[path.name for path in info_files]}")

    collection_info = json.loads(info_files[0].read_text(encoding="utf-8"))
    if not isinstance(collection_info, dict):
        raise ValueError(f"Collection info must contain a JSON object: {info_files[0]}")
    try:
        settings = collection_info["settings"]
        environment_settings = settings["environment"]
        required_values = {
            "settings.sampling_time": settings["sampling_time"],
            "settings.scenario_time_begin": settings["scenario_time_begin"],
            "settings.scenario_time_end": settings["scenario_time_end"],
            "settings.environment.reward_settings": environment_settings["reward_settings"],
        }
    except (KeyError, TypeError) as error:
        raise ValueError(f"Collection info is missing required settings: {info_files[0]}") from error
    if any(value is None for value in required_values.values()):
        missing = [name for name, value in required_values.items() if value is None]
        raise ValueError(f"Collection info contains empty required settings {missing}: {info_files[0]}")
    return collection_info


def calculate_reward_settings_hash(reward_settings: Mapping[str, Any]) -> str:
    """Return a SHA-256 fingerprint of the collection's reward settings.

    Sorting JSON keys ensures that key order does not alter the result; changing
    a reward value does. The fingerprint is provenance metadata and is not
    consumed by IQL training.

    Args:
        reward_settings: Reward parameters read from the collection info file.

    Returns:
        A 64-character hexadecimal SHA-256 string.
    """

    serialized = json.dumps(dict(reward_settings), sort_keys=True).encode()
    return hashlib.sha256(serialized).hexdigest()


def main() -> None:
    """Convert the selected simulation trajectory collection."""

    # Edit these paths when converting another collection or choosing a new
    # output name. Collection timing and sampling are read from *_info.json.
    source_directory = HNHT_ROOT / "results" / "iql_automatic_dataset"
    output_dataset = HNHT_ROOT / "results" / "iql_datasets" / "automatic_simulation_v0.1.npz"
    state_variable_file = HNHT_ROOT / "experiments/rl/iql/state_variables_simulation.csv"

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    prepare_simulation_dataset(
        source_dir=source_directory.resolve(),
        output_path=output_dataset.resolve(),
        state_file=state_variable_file.resolve(),
        source_controller="automatic",
    )


if __name__ == "__main__":
    main()
