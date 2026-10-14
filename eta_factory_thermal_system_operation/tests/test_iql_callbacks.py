from __future__ import annotations

import random
from pathlib import Path

import pytest
import yaml

from eta_factory_thermal_system_operation.agents.offline_rl.common.networks import NetworkSpec
from eta_factory_thermal_system_operation.agents.offline_rl.iql import callbacks
from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import IQLRunMetadata, IQLWandbLogger
from eta_factory_thermal_system_operation.agents.offline_rl.iql.sweep_runner import (
    _validate_sweep_config,
    resolve_trial_config,
    sample_network_spec,
)
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import IQLConfig

SWEEP_PATH = Path(__file__).parents[1] / "eta_hnht_only" / "experiments" / "rl" / "iql" / "sweeps" / "sweep.yaml"


class _FakeConfig(dict):
    def update(self, values, *, allow_val_change=False) -> None:
        del allow_val_change
        super().update(values)


class _FakeArtifact:
    def __init__(self, *, name: str, metadata: dict, **kwargs) -> None:
        self.name = name
        self.type = kwargs["type"]
        self.metadata = metadata
        self.files: list[str] = []

    def add_file(self, path: str) -> None:
        self.files.append(path)


class _FakeRun:
    def __init__(self) -> None:
        self.id = "fake-run-id"
        self.config = _FakeConfig()
        self.summary: dict = {}
        self.logged: list[dict] = []
        self.artifacts: list[_FakeArtifact] = []
        self.metric_definitions: list[tuple[tuple, dict]] = []

    def define_metric(self, *args, **kwargs) -> None:
        self.metric_definitions.append((args, kwargs))

    def log(self, values: dict) -> None:
        self.logged.append(values)

    def log_artifact(self, artifact: _FakeArtifact) -> None:
        self.artifacts.append(artifact)


def _metadata(tmp_path: Path) -> IQLRunMetadata:
    return IQLRunMetadata(
        dataset_path=tmp_path / "dataset.npz",
        dataset_hash="dataset-hash",
        requested_steps=100,
        log_interval=10,
        transition_count=200,
        episode_count=4,
        observation_dim=19,
        represented_action_count=49,
        python_version="3.12.10",
        torch_version="2.10.0",
        torchrl_version="0.11.1",
        tensordict_version="0.11.0",
    )


def test_wandb_logger_only_logs_to_existing_run(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(callbacks.wandb, "Artifact", _FakeArtifact)
    run = _FakeRun()
    logger = IQLWandbLogger(run, evaluation_prefixes=("eval_primary",))
    config = IQLConfig(
        observation_dim=19, action_count=81, critic=NetworkSpec((64, 32), ("relu", "tanh"), (True, False))
    )

    logger.on_train_start(config, _metadata(tmp_path))
    logger.on_train_metrics(10, {"loss_actor": 1.5})
    logger.on_evaluation_end({"eval_primary/reward_total": 42.0}, step=50_000)
    checkpoint = tmp_path / "model.pt"
    history = tmp_path / "model.history.json"
    checkpoint.write_bytes(b"checkpoint")
    history.write_text("[]", encoding="utf-8")
    logger.on_checkpoint_saved(checkpoint, history)

    assert (("eval_primary/*",), {"step_metric": "trainer/step"}) in run.metric_definitions
    assert run.config["critic_architecture"] == "64 relu+ln, 32 tanh"
    assert run.config["resolved_iql_config"]["critic"]["hidden_dims"] == (64, 32)
    assert run.config["run"]["dataset_hash"] == "dataset-hash"
    assert run.logged == [
        {"trainer/step": 10, "train/loss_actor": 1.5},
        {"eval_primary/reward_total": 42.0, "trainer/step": 50_000},
    ]
    assert run.summary["eval_primary/reward_total"] == 42.0
    assert run.artifacts[0].metadata["dataset_sha256"] == "dataset-hash"
    assert set(run.artifacts[0].files) == {str(checkpoint), str(history)}


def test_unavailable_evaluation_clears_previous_checkpoint_metric() -> None:
    run = _FakeRun()
    logger = IQLWandbLogger(run)
    metric = "eval_primary/costs_of_thermal_energy"
    logger.on_evaluation_end({metric: 0.1}, step=50_000)
    logger.on_evaluation_end({metric: float("nan")}, step=100_000)
    assert run.summary[metric] is None
    assert run.logged[-1][metric] is None


def test_architectures_are_sampled_per_network_and_layer() -> None:
    space = yaml.safe_load(SWEEP_PATH.read_text(encoding="utf-8"))["parameters"]["architecture_space"]["value"]
    rng = random.Random("123:fake-run-id")
    specs = [sample_network_spec(space, rng) for _ in range(30)]

    for spec in specs:
        assert len(spec.hidden_dims) in space["layer_count"]
        assert set(spec.hidden_dims) <= set(space["hidden_dim"])
        assert set(spec.activations) <= set(space["activation"])
        assert set(spec.layer_norms) <= set(space["layer_norm"])
    # Layers inside one network are drawn independently.
    assert any(len(set(spec.hidden_dims)) > 1 for spec in specs)
    assert any(len(set(spec.activations)) > 1 for spec in specs)
    assert any(len(set(spec.layer_norms)) > 1 for spec in specs)


def test_trial_config_separates_budget_and_samples_three_networks() -> None:
    parameters = yaml.safe_load(SWEEP_PATH.read_text(encoding="utf-8"))["parameters"]
    wandb_values = {name: spec.get("value", spec.get("values", [None])[0]) for name, spec in parameters.items()}
    wandb_values.update(temperature=1.0, actor_learning_rate=1e-4, critic_learning_rate=1e-4, value_learning_rate=1e-4)

    values, n_steps, log_interval = resolve_trial_config(wandb_values, random.Random(7))
    config = IQLConfig.from_mapping(values, observation_dim=19)

    assert (n_steps, log_interval) == (400_000, 100)
    assert "architecture_space" not in values
    assert {type(config.actor), type(config.critic), type(config.value)} == {NetworkSpec}
    assert config.action_count == 81


def test_sweep_yaml_is_valid_and_unknown_parameters_are_rejected() -> None:
    sweep_config = yaml.safe_load(SWEEP_PATH.read_text(encoding="utf-8"))
    _validate_sweep_config(sweep_config)

    sweep_config["parameters"]["hidden_dim"] = {"values": [50]}
    with pytest.raises(ValueError, match="hidden_dim"):
        _validate_sweep_config(sweep_config)
