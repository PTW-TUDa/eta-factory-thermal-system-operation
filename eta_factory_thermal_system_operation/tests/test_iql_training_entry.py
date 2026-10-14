from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch

from eta_factory_thermal_system_operation.agents.offline_rl.common.dataset import DATASET_SCHEMA_VERSION, OfflineDataset
from eta_factory_thermal_system_operation.agents.offline_rl.common.networks import NetworkSpec
from eta_factory_thermal_system_operation.agents.offline_rl.iql import training
from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import IQLTrainingCallback
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import IQLConfig
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import train


class _RecordingCallback(IQLTrainingCallback):
    """Record callback events in order."""

    def __init__(self) -> None:
        self.events: list[str] = []
        self.config: IQLConfig | None = None

    def on_train_start(self, config, metadata) -> None:
        self.config = config
        self.events.append(f"start:{metadata.requested_steps}")

    def on_train_metrics(self, step, metrics) -> None:
        self.events.append(f"metrics:{step}")

    def on_checkpoint_saved(self, checkpoint_path, history_path) -> None:
        self.events.append(f"saved:{checkpoint_path.name}:{history_path.name}")


def _dataset_file(tmp_path: Path) -> Path:
    rng = np.random.default_rng(3)
    observations = rng.normal(size=(32, 2)).astype(np.float32)
    dataset = OfflineDataset(
        observations=observations,
        actions=(observations[:, 0] > 0).astype(np.int64),
        rewards=np.ones(32, dtype=np.float32),
        next_observations=observations,
        terminated=np.array([False] * 31 + [True]),
        truncated=np.zeros(32, dtype=bool),
        episode_id=np.zeros(32, dtype=np.int64),
        timestep=np.arange(32),
        metadata={"schema_version": DATASET_SCHEMA_VERSION, "observation_names": ["a", "b"]},
    )
    return dataset.save(tmp_path / "dataset.npz")


def test_train_iql_trains_evaluates_and_saves_explicitly(tmp_path: Path) -> None:
    callback = _RecordingCallback()
    evaluated: list[int] = []

    trainer, history = training.train_iql(
        dataset_path=_dataset_file(tmp_path),
        config_values={"action_count": 2, "actor": {"hidden_dims": [8]}, "batch_size": 8, "device": "cpu"},
        n_steps=4,
        log_interval=2,
        callback=callback,
        evaluation_interval=3,
        on_evaluation=lambda trainer, step: evaluated.append(step),
    )
    assert not (tmp_path / "model.pt").exists()
    checkpoint = training.save_model(trainer, history, tmp_path / "model.pt", callback=callback)

    assert callback.config.actor == NetworkSpec((8,))
    assert evaluated == [3, 4]
    assert [row["step"] for row in history] == [2.0, 4.0]
    assert callback.events == ["start:4", "metrics:2", "metrics:4", "saved:model.pt:model.history.json"]
    assert torch.load(checkpoint, weights_only=False)["step"] == 4
    assert len(json.loads((tmp_path / "model.history.json").read_text())) == 2


def test_train_entry_hardcodes_a_valid_best_configuration() -> None:
    config = IQLConfig.from_mapping(train.CONFIG_VALUES, observation_dim=19)

    assert config.actor == config.critic == config.value == NetworkSpec((200, 200, 200), ("silu",) * 3)
    assert config.batch_size == 128
    assert train.N_STEPS == 150_000
    assert train.DATASET_PATH.name == "04_eneffco_dataset.npz"


def test_train_entry_evaluates_final_checkpoint(monkeypatch, tmp_path: Path) -> None:
    observed: dict = {}

    def fake_evaluate(checkpoint: Path, **kwargs) -> dict[str, float]:
        observed.update(checkpoint=checkpoint, **kwargs)
        return {"eval_primary/reward_total": 42.0}

    monkeypatch.setattr(train, "evaluate_iql_checkpoint", fake_evaluate)
    checkpoint = tmp_path / "model.pt"

    metrics = train.evaluate_final_checkpoint(checkpoint, run_id="run123")

    assert metrics == {"eval_primary/reward_total": 42.0}
    assert observed["checkpoint"] == checkpoint
    assert observed["scenario_name"] == "single_14_day"
    assert observed["results_relpath"] == "results/iql_training"
    assert observed["run_name"] == "model_real_world_run123"
