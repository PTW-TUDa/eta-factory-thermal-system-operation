from __future__ import annotations

from pathlib import Path

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import train
from eta_factory_thermal_system_operation.utils.rl_utils.iql import training
from eta_factory_thermal_system_operation.utils.rl_utils.iql.callbacks import (
    IQLRunMetadata,
    IQLTrainingCallback,
)
from eta_factory_thermal_system_operation.utils.rl_utils.iql.trainer import IQLConfig


class _SweepStepsCallback(IQLTrainingCallback):
    """Replace the baseline update budget as a W&B sweep callback would."""

    def start(
        self,
        algorithm_config: dict,
        metadata: IQLRunMetadata,
    ) -> dict:
        del metadata
        resolved_config = dict(algorithm_config)
        resolved_config["n_steps"] = 17
        return resolved_config


class _Dataset:
    """Provide only the dataset attributes consumed by ``train_iql``."""

    observations = np.zeros((4, 2), dtype=np.float32)
    actions = np.zeros(4, dtype=np.int64)
    episode_ids = np.array([0], dtype=np.int64)
    n_transitions = 4
    observation_dim = 2


class _Trainer:
    """Capture resolved configuration and update count without running Torch."""

    def __init__(self, config_values: dict) -> None:
        self.config_values = config_values
        self.training_steps: int | None = None

    @classmethod
    def for_dataset(cls, dataset, config_values, **kwargs) -> _Trainer:
        del dataset, kwargs
        return cls(dict(config_values))

    def train(self, dataset, *, n_steps: int, callback, log_interval: int) -> list:
        del dataset, callback, log_interval
        self.training_steps = n_steps
        return []

    def save(self, checkpoint_path: Path) -> None:
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_path.write_bytes(b"checkpoint")


def test_train_iql_uses_sweep_resolved_n_steps(monkeypatch, tmp_path: Path) -> None:
    """Ensure ``n_steps`` is swept but never passed into ``IQLConfig``."""

    monkeypatch.setattr(training.OfflineDataset, "load", lambda path: _Dataset())
    monkeypatch.setattr(training, "dataset_sha256", lambda path: "dataset-hash")
    monkeypatch.setattr(training, "fit_normalization", lambda observations: None)
    monkeypatch.setattr(training, "IQLTrainer", _Trainer)

    trainer, _ = training.train_iql(
        dataset_path=tmp_path / "dataset.npz",
        checkpoint_path=tmp_path / "model.pt",
        config_values={"expectile": 0.7},
        n_steps=100,
        log_interval=10,
        callback=_SweepStepsCallback(),
    )

    assert trainer.training_steps == 17
    assert trainer.config_values == {"expectile": 0.7}


def test_real_world_training_entry_uses_valid_preset(monkeypatch) -> None:
    captured: dict = {}

    def capture_training(**kwargs) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(train, "run_training", capture_training)

    train.main()

    config = IQLConfig.from_mapping(captured["config_values"], observation_dim=19)
    assert config.hidden_dims == (512, 512)
    assert config.batch_size == 512
    assert config.device == "auto"
    assert captured["n_steps"] == 50_000
    assert captured["dataset_path"].name == "04_eneffco_dataset.npz"
