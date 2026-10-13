from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import torch
from torch import nn

from eta_factory_thermal_system_operation.agents.offline_rl.common.dataset import (
    DATASET_SCHEMA_VERSION,
    OfflineDataset,
    TorchTransitionDataset,
    fit_normalization,
)
from eta_factory_thermal_system_operation.agents.offline_rl.common.networks import NetworkSpec, make_mlp
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import (
    IQLConfig,
    IQLTrainer,
    _batch_from_indices,
)


def _synthetic_dataset() -> OfflineDataset:
    rng = np.random.default_rng(7)
    observations = rng.normal(size=(64, 2)).astype(np.float32)
    actions = (observations[:, 0] > 0).astype(np.int64)
    return OfflineDataset(
        observations=observations,
        actions=actions,
        rewards=(actions == (observations[:, 0] > 0)).astype(np.float32),
        next_observations=observations + 0.01,
        terminated=np.array([False] * 63 + [True]),
        truncated=np.array([False] * 31 + [True] + [False] * 32),
        episode_id=np.repeat(np.arange(2), 32),
        timestep=np.tile(np.arange(32), 2),
        metadata={
            "schema_version": DATASET_SCHEMA_VERSION,
            "observation_names": ["first", "second"],
            "action_map": "test",
            "sampling_time_seconds": 180,
            "source_type": "simulation",
            "source_controller": "test",
            "source_interval": {"begin": "2025-01-01", "end": "2025-01-02"},
            "reward_config_digest": "test",
        },
    )


def _trainer(dataset: OfflineDataset) -> IQLTrainer:
    network = NetworkSpec(hidden_dims=(16, 16))
    return IQLTrainer(
        IQLConfig(
            observation_dim=2,
            action_count=2,
            actor=network,
            critic=network,
            value=network,
            batch_size=16,
            seed=3,
            device="cpu",
        ),
        normalization=fit_normalization(dataset.observations),
        observation_names=dataset.observation_names,
    )


def test_expectile_loss_matches_small_example() -> None:
    dataset = _synthetic_dataset()
    trainer = _trainer(dataset)
    difference = torch.tensor([-2.0, 1.0])
    loss = trainer.loss_module.loss_value_diff(difference, expectile=0.7)
    np.testing.assert_allclose(loss.detach().numpy(), np.array([1.2, 0.7]), atol=1e-6)


def test_per_layer_architecture_builds_expected_modules() -> None:
    spec = NetworkSpec.from_mapping(
        {"hidden_dims": [50, 200], "activations": ["silu", "tanh"], "layer_norms": [True, False]}
    )
    network = make_mlp(2, spec, 3)

    assert spec.describe() == "50 silu+ln, 200 tanh"
    assert [type(module) for module in network] == [
        nn.Linear,
        nn.LayerNorm,
        nn.SiLU,
        nn.Linear,
        nn.Tanh,
        nn.Linear,
    ]
    assert network(torch.zeros(4, 2)).shape == (4, 3)


def test_legacy_shared_architecture_config_is_converted() -> None:
    legacy = {
        "observation_dim": 2,
        "action_count": 2,
        "hidden_dims": [200, 200],
        "hidden_activations": ["silu", "silu"],
        "hidden_layer_norms": [False, True],
        "actor_hidden_dims": [],
        "actor_hidden_activations": [],
        "actor_hidden_layer_norms": [],
        "critic_hidden_dims": [64],
        "critic_hidden_activations": [],
        "critic_hidden_layer_norms": [],
        "value_hidden_dims": [],
        "value_hidden_activations": ["tanh", "tanh"],
        "value_hidden_layer_norms": [],
    }

    config = IQLConfig.from_mapping(legacy)

    assert config.actor == NetworkSpec((200, 200), ("silu", "silu"), (False, True))
    # A network with its own widths used ReLU without layer norm in the legacy format.
    assert config.critic == NetworkSpec((64,), ("relu",), (False,))
    assert config.value == NetworkSpec((200, 200), ("tanh", "tanh"), (False, True))


def test_legacy_checkpoint_reloads_with_identical_predictions(tmp_path: Path) -> None:
    dataset = _synthetic_dataset()
    trainer = _trainer(dataset)
    checkpoint = trainer.save(tmp_path / "model.pt")
    payload = torch.load(checkpoint, weights_only=False)
    payload["config"] = {
        **{key: value for key, value in payload["config"].items() if key not in {"actor", "critic", "value"}},
        "hidden_dims": [16, 16],
        "hidden_activations": ["relu", "relu"],
        "hidden_layer_norms": [False, False],
    }
    torch.save(payload, checkpoint)

    loaded = IQLTrainer.load(checkpoint, device="cpu")

    assert loaded.config == trainer.config
    np.testing.assert_array_equal(loaded.predict(dataset.observations[:8]), trainer.predict(dataset.observations[:8]))


def test_unknown_settings_and_out_of_range_actions_are_rejected() -> None:
    with pytest.raises(ValueError, match="hidden_dim"):
        IQLConfig.from_mapping({"action_count": 2, "hidden_dim": 50}, observation_dim=2)
    dataset = _synthetic_dataset()
    trainer = IQLTrainer(
        IQLConfig(observation_dim=2, action_count=2, batch_size=16, device="cpu"),
        normalization=fit_normalization(dataset.observations),
        observation_names=dataset.observation_names,
    )
    object.__setattr__(dataset, "actions", np.full_like(dataset.actions, 2))
    with pytest.raises(ValueError, match="action_count"):
        trainer.train(dataset, n_steps=1)


def test_discrete_iql_configuration_and_parameter_groups() -> None:
    dataset = _synthetic_dataset()
    trainer = _trainer(dataset)
    loss = trainer.loss_module

    assert loss.action_space == "categorical"
    assert loss.num_qvalue_nets == 2
    assert loss.temperature == trainer.config.temperature
    assert loss.expectile == trainer.config.expectile
    assert trainer.target_updater.eps == 1 - trainer.config.target_update_rate

    parameter_groups = (
        {id(parameter) for parameter in loss.actor_network_params.parameters()},
        {id(parameter) for parameter in loss.qvalue_network_params.parameters()},
        {id(parameter) for parameter in loss.value_network_params.parameters()},
    )
    assert parameter_groups[0].isdisjoint(parameter_groups[1])
    assert parameter_groups[0].isdisjoint(parameter_groups[2])
    assert parameter_groups[1].isdisjoint(parameter_groups[2])


def test_independent_architectures_train_and_reload(tmp_path: Path) -> None:
    dataset = _synthetic_dataset()
    config = IQLConfig.from_mapping(
        {
            "action_count": 2,
            "actor": {"hidden_dims": [64, 32], "activations": ["relu", "tanh"], "layer_norms": [True, False]},
            "critic": {"hidden_dims": [128, 128, 64], "activations": ["tanh"] * 3, "layer_norms": [False, False, True]},
            "value": {"hidden_dims": [50, 50], "activations": ["silu", "tanh"], "layer_norms": [True, True]},
            "batch_size": 16,
            "device": "cpu",
        },
        observation_dim=2,
    )
    trainer = IQLTrainer(
        config,
        normalization=fit_normalization(dataset.observations),
        observation_names=dataset.observation_names,
    )
    for network, module in (
        ("actor", trainer.loss_module.actor_network),
        ("critic", trainer.loss_module.qvalue_network),
        ("value", trainer.loss_module.value_network),
    ):
        widths = [layer.out_features for layer in module.modules() if isinstance(layer, nn.Linear)]
        assert tuple(widths[:-1]) == getattr(config, network).hidden_dims

    history = trainer.train(dataset, n_steps=2, log_interval=1)
    assert all(np.isfinite(value) for row in history for value in row.values())
    checkpoint = trainer.save(tmp_path / "independent_model.pt")
    loaded = IQLTrainer.load(checkpoint, device="cpu")
    assert loaded.config == config
    np.testing.assert_array_equal(loaded.predict(dataset.observations[:4]), trainer.predict(dataset.observations[:4]))
    loaded.train(dataset, n_steps=1, log_interval=1)


@pytest.mark.parametrize("network", ["actor", "critic", "value"])
@pytest.mark.parametrize(
    "settings",
    [
        {"hidden_dims": [-1]},
        {"hidden_dims": [8], "activations": ["relu", "tanh"]},
        {"hidden_dims": [8], "activations": ["invalid"]},
        {"hidden_dims": [8], "layer_norms": [1]},
        {"activations": ["relu"]},
    ],
)
def test_invalid_network_architectures_are_rejected(network: str, settings: dict) -> None:
    with pytest.raises(ValueError, match=f"Invalid {network} network"):
        IQLConfig.from_mapping({"action_count": 2, network: settings}, observation_dim=2)


def test_torchrl_loss_matches_discrete_iql_equations() -> None:
    dataset = _synthetic_dataset()
    trainer = _trainer(dataset)
    torch_dataset = TorchTransitionDataset(dataset, trainer.normalization)
    batch = _batch_from_indices(torch_dataset, torch.tensor([0, 1, 2, 3]), torch.device("cpu"))
    batch["next", "done"] = torch.ones(4, 1, dtype=torch.bool)
    batch["next", "terminated"] = torch.ones(4, 1, dtype=torch.bool)
    loss = trainer.loss_module
    calculated = loss(batch.clone())

    with loss.actor_network_params.to_module(loss.actor_network):
        log_probability = loss.actor_network.get_dist(batch).log_prob(batch["action"])

    target_q_td = batch.select(*loss.qvalue_network.in_keys, strict=False)
    target_q_td = loss._vmap_qvalue_networkN0(target_q_td, loss.target_qvalue_network_params)
    target_q = target_q_td["state_action_value"]
    chosen_target_q = target_q.gather(
        -1,
        batch["action"].reshape(1, -1, 1).expand(target_q.shape[0], -1, 1),
    ).squeeze(-1)
    minimum_target_q = chosen_target_q.min(dim=0).values

    value_td = batch.select(*loss.value_network.in_keys, strict=False)
    with loss.value_network_params.to_module(loss.value_network):
        loss.value_network(value_td)
    value = value_td["state_value"].squeeze(-1)

    advantage = minimum_target_q - value.detach()
    manual_actor = -(torch.exp(advantage * loss.temperature).clamp_max(100) * log_probability).mean()
    weights = torch.where(advantage > 0, loss.expectile, 1 - loss.expectile)
    manual_value = (weights * advantage.square()).mean()

    current_q_td = batch.select(*loss.qvalue_network.in_keys, strict=False)
    current_q_td = loss._vmap_qvalue_networkN0(current_q_td, loss.qvalue_network_params)
    current_q = current_q_td["state_action_value"]
    chosen_current_q = current_q.gather(
        -1,
        batch["action"].reshape(1, -1, 1).expand(current_q.shape[0], -1, 1),
    ).squeeze(-1)
    q_target = batch["next", "reward"].squeeze(-1)
    manual_q = (chosen_current_q - q_target).square().sum(dim=0).mean()

    torch.testing.assert_close(calculated["loss_actor"], manual_actor)
    torch.testing.assert_close(calculated["loss_value"], manual_value)
    torch.testing.assert_close(calculated["loss_qvalue"], manual_q)


def test_truncation_does_not_disable_bootstrapping() -> None:
    dataset = _synthetic_dataset()
    torch_dataset = TorchTransitionDataset(dataset, fit_normalization(dataset.observations))
    batch = _batch_from_indices(torch_dataset, torch.tensor([31, 63]), torch.device("cpu"))
    np.testing.assert_array_equal(batch["next", "done"].numpy().reshape(-1), np.array([False, True]))
    np.testing.assert_array_equal(batch["next", "terminated"].numpy().reshape(-1), np.array([False, True]))


def test_q_diagnostics_match_recorded_action_predictions_and_targets() -> None:
    dataset = _synthetic_dataset()
    trainer = _trainer(dataset)
    torch_dataset = TorchTransitionDataset(dataset, trainer.normalization)
    batch = _batch_from_indices(torch_dataset, torch.tensor([0, 1, 2, 63]), torch.device("cpu"))

    diagnostics = trainer._q_diagnostics(batch)
    loss = trainer.loss_module

    q_tensordict = batch.select(*loss.qvalue_network.in_keys, strict=False)
    q_tensordict = loss._vmap_qvalue_networkN0(q_tensordict, loss.qvalue_network_params)
    all_action_values = q_tensordict["state_action_value"]
    actions = batch["action"].reshape(1, -1, 1).expand(all_action_values.shape[0], -1, 1)
    predicted_q = all_action_values.gather(-1, actions).squeeze(-1)

    next_tensordict = batch.select("next", *loss.actor_network.in_keys, loss.tensor_keys.action, strict=False)
    target_q = loss.value_estimator.value_estimate(
        next_tensordict,
        target_params=loss.target_value_network_params,
    ).squeeze(-1)
    absolute_td_error = (predicted_q - target_q.unsqueeze(0)).abs()

    diagnostics = {name: float(value) for name, value in diagnostics.items()}
    assert diagnostics["q/predicted_mean"] == pytest.approx(float(predicted_q.mean().detach()))
    assert diagnostics["q/predicted_std"] == pytest.approx(float(predicted_q.std(unbiased=False).detach()))
    assert diagnostics["q/target_mean"] == pytest.approx(float(target_q.mean().detach()))
    assert diagnostics["q/target_std"] == pytest.approx(float(target_q.std(unbiased=False).detach()))
    assert diagnostics["q/td_error_mean"] == pytest.approx(float(absolute_td_error.mean().detach()))
    assert diagnostics["q/td_error_max"] == pytest.approx(float(absolute_td_error.max().detach()))


def test_update_is_finite_and_checkpoint_reloads_predictions(tmp_path: Path) -> None:
    dataset = _synthetic_dataset()
    trainer = _trainer(dataset)
    evaluated_steps: list[int] = []
    history = trainer.train(
        dataset,
        n_steps=3,
        log_interval=1,
        evaluation_interval=2,
        on_evaluation=lambda trainer, step: evaluated_steps.append(step),
    )
    assert trainer.step == 3
    assert evaluated_steps == [2, 3]
    assert all(np.isfinite(value) for row in history for value in row.values())

    observations = {
        "first": dataset.observations[:4, 0],
        "second": dataset.observations[:4, 1],
    }
    actions_before = trainer.predict(observations)
    checkpoint = trainer.save(tmp_path / "model.pt")
    loaded = IQLTrainer.load(checkpoint, device="cpu")
    np.testing.assert_array_equal(loaded.predict(observations), actions_before)
    assert loaded.step == trainer.step
