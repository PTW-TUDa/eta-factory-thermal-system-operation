"""Build a canonical IQL NPZ dataset from prepared real-world measurements."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.simulation.prepare import (
    read_agent_observation_names,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    ActionMapConverter,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.reward_calculation import (
    RewardCalculator,
)
from eta_factory_thermal_system_operation.utils.rl_utils.iql.dataset import (
    DATASET_SCHEMA_VERSION,
    OfflineDataset,
    dataset_sha256,
)

logger = logging.getLogger(__name__)

ComponentActionRecovery = Callable[[pd.Series, pd.Series], np.ndarray]


def _binary_value(state: pd.Series, name: str) -> bool:
    """Read a measured boolean without treating ``NaN`` as truthy."""
    value = state[name]
    if pd.isna(value) or value not in (0, 1, False, True):
        raise ValueError(f"Action recovery requires binary '{name}', got {value!r}.")
    return bool(value)


def _is_automatic(state: pd.Series, access_mode_names: tuple[str, ...]) -> bool:
    """Return whether all system components were controlled automatically."""
    return not any(_binary_value(state, name) for name in access_mode_names)


def _is_automatic_transition(
    current_state: pd.Series,
    next_state: pd.Series,
    access_mode_names: tuple[str, ...],
) -> bool:
    """Return whether all components are automatic at both transition endpoints."""
    return _is_automatic(current_state, access_mode_names) and _is_automatic(next_state, access_mode_names)


def _pump_is_on(state: pd.Series, power_name: str) -> bool:
    """Recover a pump's on-state from positive measured electrical power."""
    power = pd.to_numeric(pd.Series([state[power_name]]), errors="coerce").iloc[0]
    if not np.isfinite(power):
        raise ValueError(f"Action recovery requires finite '{power_name}', got {state[power_name]!r}.")
    return bool(power > 0)


def recover_chp1_action(current_state: pd.Series, next_state: pd.Series) -> int:
    """Recover the CHP1 action: 0=off, 1=59 degC, 2=74 degC.

    The building automation maps ``bSetStatusOn`` directly to ``bStatusOn``.
    The unavailable temperature setpoint is reconstructed from production mode.
    Recovery is only possible when all CHP1 components are in automatic mode at
    both transition endpoints.
    """
    automatic_operation = _is_automatic_transition(
        current_state,
        next_state,
        (
            "HNHT_CHP1System_nAccessMode",
            "HNHT_CHP1System_RV321_nAccessMode",
            "HNHT_CHP1System_PU321_nAccessMode",
            "HNHT_CHP1System_CHP_nAccessMode",
        ),
    )
    if automatic_operation:
        if _binary_value(next_state, "HNHT_CHP1System_bStatusOn"):
            if _binary_value(current_state, "bProductionModeActivated"):
                return 2
            return 1
        return 0
    return -1  # unknown action when not in automatic operation


def recover_chp2_action(current_state: pd.Series, next_state: pd.Series) -> int:
    """Recover the CHP2 action using the same rules as CHP1."""
    automatic_operation = _is_automatic_transition(
        current_state,
        next_state,
        (
            "HNHT_CHP2System_nAccessMode",
            "HNHT_CHP2System_RV322_nAccessMode",
            "HNHT_CHP2System_PU322_nAccessMode",
            "HNHT_CHP2System_CHP_nAccessMode",
        ),
    )
    if automatic_operation:
        if _binary_value(next_state, "HNHT_CHP2System_bStatusOn"):
            if _binary_value(current_state, "bProductionModeActivated"):
                return 2
            return 1
        return 0
    return -1  # unknown action when not in automatic operation


def recover_boiler_action(current_state: pd.Series, next_state: pd.Series) -> int:
    """Recover the boiler action: 0=off, 1=59 degC, 2=74 degC.

    The building automation maps ``bSetStatusOn`` directly to ``bStatusOn``.
    The unavailable temperature setpoint is reconstructed from production mode.
    Recovery is only possible when all boiler components are in automatic mode
    at both transition endpoints.
    """
    automatic_operation = _is_automatic_transition(
        current_state,
        next_state,
        (
            "HNHT_CondensingBoilerSystem_nAccessMode",
            "HNHT_CondensingBoilerSystem_SV331_nAccessMode",
            "HNHT_CondensingBoilerSystem_RV331_nAccessMode",
        ),
    )
    if automatic_operation:
        if _binary_value(next_state, "HNHT_CondensingBoilerSystem_controlState_bStatusOn"):
            if _binary_value(current_state, "bProductionModeActivated"):
                return 2
            return 1
        return 0
    return -1  # unknown action when not in automatic operation


def recover_vsi_action(current_state: pd.Series, next_state: pd.Series) -> int:
    """Recover the VSI action: 0=discharge, 1=idle, 2=charge.

    PU305 indicates charging and PU306 indicates discharging.
    """
    automatic_operation = _is_automatic_transition(
        current_state,
        next_state,
        (
            "HNHT_VSIStorageSystem_nAccessMode",
            "HNHT_VSIStorageSystem_PU305_nAccessMode",
            "HNHT_VSIStorageSystem_PU306_nAccessMode",
            "HNHT_VSIStorageSystem_SV305_nAccessMode",
            "HNHT_VSIStorageSystem_SV306_nAccessMode",
            "HNHT_VSIStorageSystem_SV307_nAccessMode",
        ),
    )
    if automatic_operation:
        if _binary_value(next_state, "HNHT_VSIStorageSystem_controlState_bStatusOn"):
            pu305_on = _pump_is_on(next_state, "HNHT_VSIStorageSystem_PU305_P_el")
            pu306_on = _pump_is_on(next_state, "HNHT_VSIStorageSystem_PU306_P_el")
            if pu305_on and pu306_on:
                return -1  # contradictory charging and discharging signals
            if pu305_on:
                return 2
            if pu306_on:
                return 0
            return -1  # unknown action when VSI is on but neither PU305 nor PU306 is on
        return 1  # idle when VSI is off
    return -1


def recover_component_actions(current_state: pd.Series, next_state: pd.Series) -> np.ndarray:
    """Recover the common ``[CHP1, CHP2, boiler, VSI]`` action vector."""
    return np.asarray(
        [
            recover_chp1_action(current_state, next_state),
            recover_chp2_action(current_state, next_state),
            recover_boiler_action(current_state, next_state),
            recover_vsi_action(current_state, next_state),
        ],
        dtype=np.int64,
    )


def convert_recovered_action(
    current_state: pd.Series,
    next_state: pd.Series,
    action_recovery: ComponentActionRecovery,
) -> int | None:
    """Recover and convert an action, or return ``None`` if it is unknown."""
    component_actions = action_recovery(current_state, next_state)
    if np.any(np.asarray(component_actions) < 0):
        return None
    converted = ActionMapConverter.convert(
        component_actions,
        source_action_map=ActionMapConverter.MULTI_DISCRETE,
        target_action_map=ActionMapConverter.DISCRETE,
    )
    return int(converted)


def select_sampling_boundaries(data: pd.DataFrame, sampling_time_seconds: int) -> pd.DataFrame:
    """Select exact measurement rows on a regular target sampling grid."""
    if not isinstance(data.index, pd.DatetimeIndex):
        raise ValueError("Prepared real-world data must have a DatetimeIndex")
    if data.index.has_duplicates or not data.index.is_monotonic_increasing:
        raise ValueError("Prepared real-world timestamps must be sorted and unique")
    if sampling_time_seconds <= 0:
        raise ValueError("sampling_time_seconds must be positive")

    frequency = pd.Timedelta(seconds=sampling_time_seconds)
    first_boundary = data.index[0].ceil(frequency)
    boundaries = pd.date_range(first_boundary, data.index[-1], freq=frequency)
    return data.reindex(boundaries)


def _reward_config_digest(reward_settings: Mapping[str, Any]) -> str:
    serialized = json.dumps(dict(reward_settings), sort_keys=True).encode()
    return hashlib.sha256(serialized).hexdigest()


def _validated_sampled_data(
    prepared_data: pd.DataFrame,
    state_file: Path,
    sampling_time_seconds: int,
) -> tuple[tuple[str, ...], pd.DataFrame]:
    """Select the sampling grid and validate every state/reward input."""
    observation_names = read_agent_observation_names(state_file)
    required_columns = set(observation_names) | set(RewardCalculator.REQUIRED_STATE_KEYS)
    missing_columns = required_columns - set(prepared_data.columns)
    if missing_columns:
        raise ValueError(f"Prepared real-world data is missing required columns: {sorted(missing_columns)}")

    sampled = select_sampling_boundaries(prepared_data, sampling_time_seconds)
    finite_columns = tuple(sorted(required_columns))
    numeric_required = sampled[list(finite_columns)].apply(pd.to_numeric, errors="coerce")
    non_finite = ~np.isfinite(numeric_required.to_numpy(dtype=float))
    if non_finite.any():
        invalid_columns = [
            column for column, invalid in zip(finite_columns, non_finite.any(axis=0), strict=True) if invalid
        ]
        raise ValueError(f"Prepared real-world data contains missing or non-finite values in: {invalid_columns}")
    return observation_names, sampled


def build_real_world_dataset(
    prepared_data: pd.DataFrame,
    *,
    state_file: Path,
    reward_settings: Mapping[str, Any],
    sampling_time_seconds: int,
    action_recovery: ComponentActionRecovery = recover_component_actions,
    consider_algorithm_permission: bool = True,
) -> OfflineDataset:
    """Build aligned ``(s, a, r, s_next)`` transitions from prepared data.

    Policy observations and their order come from ``state_file``. The prepared
    input is expected to be complete; missing or non-finite required values
    fail validation before transition construction. Actions are recovered from
    the current/next measurement pair, converted from the four-component
    representation to ``Discrete(81)``, and stored in the canonical
    :class:`OfflineDataset` schema.
    """
    observation_names, sampled = _validated_sampled_data(prepared_data, state_file, sampling_time_seconds)

    reward_calculator = RewardCalculator(sampling_time_seconds, dict(reward_settings))
    observations: list[np.ndarray] = []
    actions: list[int] = []
    rewards: list[float] = []
    next_observations: list[np.ndarray] = []
    terminated: list[bool] = []
    truncated: list[bool] = []
    episode_ids: list[int] = []
    timesteps: list[int] = []
    episode_id = 0
    timestep = 0
    excluded_unrecoverable_transitions = 0
    for position in range(len(sampled) - 1):
        current_state = sampled.iloc[position]
        next_state = sampled.iloc[position + 1]
        if consider_algorithm_permission and not bool(current_state["Strategy_localState_bAlgorithmPermission_HNHT"]):
            continue

        try:
            action = convert_recovered_action(current_state, next_state, action_recovery)
        except (KeyError, TypeError, ValueError, NotImplementedError) as error:
            timestamp = sampled.index[position]
            raise ValueError(f"Could not recover action for transition starting at {timestamp}.") from error
        if action is None:
            excluded_unrecoverable_transitions += 1
            if rewards and not terminated[-1] and not truncated[-1]:
                truncated[-1] = True
                episode_id += 1
                timestep = 0
            continue

        reward_state = next_state.to_dict()
        previous_state = current_state.to_dict()
        reward = reward_calculator.calc_reward(reward_state, previous_state, timestep)
        if not np.isfinite(reward):
            raise ValueError(f"Reward is non-finite for transition starting at {sampled.index[position]}.")

        observations.append(current_state[list(observation_names)].to_numpy(dtype=np.float32))
        actions.append(action)
        rewards.append(reward)
        next_observations.append(next_state[list(observation_names)].to_numpy(dtype=np.float32))
        is_terminated = consider_algorithm_permission and not bool(
            next_state["Strategy_localState_bAlgorithmPermission_HNHT"]
        )
        terminated.append(is_terminated)
        truncated.append(False)
        episode_ids.append(episode_id)
        timesteps.append(timestep)
        if is_terminated:
            episode_id += 1
            timestep = 0
        else:
            timestep += 1

    if not rewards:
        raise ValueError("No real-world transitions could be built.")
    if not terminated[-1]:
        truncated[-1] = True

    metadata = {
        "schema_version": DATASET_SCHEMA_VERSION,
        "observation_names": list(observation_names),
        "action_map": ActionMapConverter.DISCRETE,
        "sampling_time_seconds": sampling_time_seconds,
        "source_type": "real_world",
        "source_controller": "automatic",
        "source_interval": {
            "begin": str(sampled.index[0]),
            "end": str(sampled.index[-1]),
        },
        "reward_config_digest": _reward_config_digest(reward_settings),
        "excluded_unrecoverable_transitions": excluded_unrecoverable_transitions,
    }
    return OfflineDataset(
        observations=np.stack(observations),
        actions=np.asarray(actions),
        rewards=np.asarray(rewards),
        next_observations=np.stack(next_observations),
        terminated=np.asarray(terminated),
        truncated=np.asarray(truncated),
        episode_id=np.asarray(episode_ids),
        timestep=np.asarray(timesteps),
        metadata=metadata,
    )


def main() -> None:
    """Build the selected prepared real-world dataset."""
    directory = Path(__file__).parent
    iql_directory = directory.parents[1]
    input_path = directory / "data" / "03_eneffco_prepared.csv"
    output_path = directory / "data" / "04_eneffco_dataset.npz"
    state_file = iql_directory / "data_sources" / "simulation" / "state_variables.csv"
    config_path = iql_directory / "config.json"

    config = json.loads(config_path.read_text(encoding="utf-8"))
    sampling_time_seconds = int(config["settings"]["sampling_time"])
    environment_config = config["settings"]["environment"]
    prepared_data = pd.read_csv(input_path, sep=";", decimal=",", index_col="time", parse_dates=True)
    dataset = build_real_world_dataset(
        prepared_data,
        state_file=state_file,
        reward_settings=environment_config["reward_settings"],
        sampling_time_seconds=sampling_time_seconds,
        action_recovery=recover_component_actions,
        consider_algorithm_permission=bool(environment_config["consider_algorithm_permission"]),
    )
    dataset.save(output_path)
    logger.info(
        "Saved %s transitions from %s episodes to %s (sha256=%s).",
        dataset.n_transitions,
        dataset.episode_ids.size,
        output_path,
        dataset_sha256(output_path),
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
