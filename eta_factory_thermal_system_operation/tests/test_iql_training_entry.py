from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np

from eta_factory_thermal_system_operation.agents.offline_rl.iql import training
from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import (
    IQLRunMetadata,
    IQLTrainingCallback,
)
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import IQLConfig
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import train


class _RecordingCallback(IQLTrainingCallback):
    """Capture the algorithm settings passed to a training callback."""

    def __init__(self) -> None:
        super().__init__()
        self.config: dict | None = None

    def start(
        self,
        algorithm_config: dict,
        metadata: IQLRunMetadata,
    ) -> dict:
        del metadata
        self.config = dict(algorithm_config)
        return self.config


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
        self.step = 0

    @classmethod
    def for_dataset(cls, dataset, config_values, **kwargs) -> _Trainer:
        del dataset, kwargs
        return cls(dict(config_values))

    def train(self, dataset, *, n_steps: int, callback, log_interval: int, evaluation_interval, on_evaluation) -> list:
        del dataset, callback, log_interval
        self.training_steps = n_steps
        for step in range(1, n_steps + 1):
            self.step = step
            if on_evaluation is not None and (step % evaluation_interval == 0 or step == n_steps):
                on_evaluation(self, step)
        return []

    def save(self, checkpoint_path: Path) -> None:
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_path.write_bytes(b"checkpoint")


def test_train_iql_keeps_n_steps_out_of_sweep_config(monkeypatch, tmp_path: Path) -> None:
    """Keep the update budget fixed outside the callback's algorithm settings."""

    monkeypatch.setattr(training.OfflineDataset, "load", lambda path: _Dataset())
    monkeypatch.setattr(training, "dataset_sha256", lambda path: "dataset-hash")
    monkeypatch.setattr(training, "fit_normalization", lambda observations: None)
    monkeypatch.setattr(training, "IQLTrainer", _Trainer)

    callback = _RecordingCallback()
    trainer, _ = training.train_iql(
        dataset_path=tmp_path / "dataset.npz",
        checkpoint_path=tmp_path / "model.pt",
        config_values={"expectile": 0.7},
        n_steps=100,
        log_interval=10,
        callback=callback,
    )

    assert trainer.training_steps == 100
    assert trainer.config_values == {"expectile": 0.7}
    assert callback.config == {"expectile": 0.7}


def test_train_iql_evaluates_at_fixed_intervals(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(training.OfflineDataset, "load", lambda path: _Dataset())
    monkeypatch.setattr(training, "dataset_sha256", lambda path: "dataset-hash")
    monkeypatch.setattr(training, "fit_normalization", lambda observations: None)
    monkeypatch.setattr(training, "IQLTrainer", _Trainer)
    evaluated_steps: list[int] = []

    trainer, _ = training.train_iql(
        dataset_path=tmp_path / "dataset.npz",
        checkpoint_path=tmp_path / "model.pt",
        config_values={"expectile": 0.7},
        n_steps=100,
        log_interval=10,
        evaluation_interval=40,
        on_evaluation=lambda trainer, step: evaluated_steps.append(step),
    )

    assert trainer.training_steps == 100
    assert evaluated_steps == [40, 80, 100]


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
    assert callable(captured["on_training_end"])


def test_train_entry_evaluates_final_checkpoint(monkeypatch, tmp_path: Path) -> None:
    observed: dict = {}

    def fake_evaluate(checkpoint: Path, **kwargs) -> dict[str, float]:
        observed.update(checkpoint=checkpoint, **kwargs)
        return {"eval_primary/reward_total": 42.0}

    monkeypatch.setattr(train, "evaluate_iql_checkpoint", fake_evaluate)
    logged: list[tuple[dict, int]] = []
    callback = SimpleNamespace(
        wandb_run=SimpleNamespace(id="run123"),
        on_evaluation_end=lambda metrics, *, step: logged.append((metrics, step)),
    )
    checkpoint = tmp_path / "model.pt"

    train.evaluate_final_checkpoint(SimpleNamespace(step=50_000), checkpoint_path=checkpoint, callback=callback)

    assert observed["checkpoint"] == checkpoint
    assert observed["scenario_name"] == "single_14_day"
    assert observed["results_relpath"] == "results/iql_training"
    assert observed["run_name"] == "model_real_world_run123"
    assert logged == [({"eval_primary/reward_total": 42.0}, 50_000)]


def test_run_training_finishes_after_final_evaluation(monkeypatch, tmp_path: Path) -> None:
    trainer = SimpleNamespace(step=50_000)
    events: list[str] = []
    monkeypatch.setattr(training, "train_iql", lambda **kwargs: (trainer, []))
    callback = SimpleNamespace(finish=lambda error: events.append("finish"))

    training.run_training(
        dataset_path=tmp_path / "dataset.npz",
        checkpoint_path=tmp_path / "model.pt",
        config_values={},
        n_steps=50_000,
        log_interval=100,
        callback=callback,
        on_training_end=lambda trained: events.append("evaluate"),
    )

    assert events == ["evaluate", "finish"]
