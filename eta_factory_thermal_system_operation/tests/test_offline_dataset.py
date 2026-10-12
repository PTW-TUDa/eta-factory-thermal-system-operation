from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from eta_factory_thermal_system_operation.agents.offline_rl.iql.dataset import (
    DATASET_SCHEMA_VERSION,
    OfflineDataset,
    build_dataset_from_trajectory_files,
    fit_normalization,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.simulation.prepare import (
    calculate_reward_settings_hash,
    read_collection_info,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    ActionMapConverter,
)
from eta_factory_thermal_system_operation.utils.rl_utils.trajectory_recorder import (
    TrajectoryRecorder,
)


def _record_episode(path: Path, name: str, offset: float) -> None:
    recorder = TrajectoryRecorder(
        path,
        metadata={"action_map": ActionMapConverter.MULTI_DISCRETE},
    )
    recorder.record_transition(
        observation={"a": np.array([offset]), "b": np.array([offset + 1])},
        action=np.array([0, 1, 2, 0]),
        reward=-1.0,
        next_observation={"a": np.array([offset + 1]), "b": np.array([offset + 2])},
        terminated=False,
        truncated=False,
    )
    recorder.record_transition(
        observation={"a": np.array([offset + 1]), "b": np.array([offset + 2])},
        action=np.array([2, 1, 0, 2]),
        reward=-2.0,
        next_observation={"a": np.array([offset + 2]), "b": np.array([offset + 3])},
        terminated=False,
        truncated=True,
    )
    recorder.reset(name)


def test_build_save_load_and_split_dataset(tmp_path: Path) -> None:
    _record_episode(tmp_path, "episode_0.npz", 0)
    _record_episode(tmp_path, "episode_1.npz", 10)

    def convert(action, source_action_map, realized_state) -> int:
        del realized_state
        return int(
            ActionMapConverter.convert(
                action,
                source_action_map=source_action_map,
                target_action_map=ActionMapConverter.DISCRETE,
            )
        )

    dataset = build_dataset_from_trajectory_files(
        sorted(tmp_path.glob("episode_*.npz")),
        observation_names=("b", "a"),
        action_converter=convert,
        metadata={
            "action_map": ActionMapConverter.DISCRETE,
            "sampling_time_seconds": 180,
            "source_type": "simulation",
            "source_controller": "test",
            "source_interval": {"begin": "2025-01-01", "end": "2025-01-02"},
            "reward_config_digest": "test",
        },
    )

    assert dataset.n_transitions == 4
    assert dataset.metadata["schema_version"] == DATASET_SCHEMA_VERSION
    np.testing.assert_array_equal(dataset.observations[0], np.array([1, 0], dtype=np.float32))
    np.testing.assert_array_equal(dataset.actions, np.array([15, 65, 15, 65]))
    np.testing.assert_array_equal(dataset.episode_id, np.array([0, 0, 1, 1]))
    np.testing.assert_array_equal(dataset.timestep, np.array([0, 1, 0, 1]))
    np.testing.assert_array_equal(dataset.truncated, np.array([False, True, False, True]))

    output_path = dataset.save(tmp_path / "canonical.npz")
    loaded = OfflineDataset.load(output_path)
    np.testing.assert_array_equal(loaded.observations, dataset.observations)
    assert json.dumps(loaded.metadata, sort_keys=True) == json.dumps(dataset.metadata, sort_keys=True)

    training, validation = loaded.split_by_episode(validation_fraction=0.5, seed=123)
    assert validation is not None
    assert set(training.episode_ids).isdisjoint(validation.episode_ids)
    assert training.n_transitions == validation.n_transitions == 2


def test_normalization_replaces_constant_standard_deviation() -> None:
    observations = np.array([[1.0, 2.0], [1.0, 4.0]], dtype=np.float32)
    stats = fit_normalization(observations)
    np.testing.assert_array_equal(stats.mean, np.array([1.0, 3.0], dtype=np.float32))
    np.testing.assert_array_equal(stats.std, np.array([1.0, 1.0], dtype=np.float32))
    np.testing.assert_allclose(stats.normalize(observations).mean(axis=0), np.zeros(2), atol=1e-6)


def test_collection_info_supplies_dataset_provenance(tmp_path: Path) -> None:
    reward_settings = {"switching_cost": 0.4, "termination_cost": 200}
    info = {
        "settings": {
            "sampling_time": 180.0,
            "scenario_time_begin": "datetime.datetime(2024, 8, 10, 1, 0)",
            "scenario_time_end": "datetime.datetime(2025, 8, 20, 0, 0)",
            "environment": {"reward_settings": reward_settings},
        }
    }
    (tmp_path / "collection_info.json").write_text(json.dumps(info), encoding="utf-8")

    loaded = read_collection_info(tmp_path)

    assert loaded["settings"]["sampling_time"] == 180.0
    assert calculate_reward_settings_hash(loaded["settings"]["environment"]["reward_settings"]) == (
        calculate_reward_settings_hash(dict(reversed(reward_settings.items())))
    )
