from __future__ import annotations

import dataclasses
import logging
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
from tensordict import TensorDict
from torch.optim import Adam
from torchrl.objectives import DiscreteIQLLoss, SoftUpdate

from eta_factory_thermal_system_operation.agents.offline_rl.common.checkpoint import (
    load_checkpoint,
    save_checkpoint,
)
from eta_factory_thermal_system_operation.agents.offline_rl.common.dataset import (
    NormalizationStats,
    OfflineDataset,
    TorchTransitionDataset,
    fit_normalization,
)
from eta_factory_thermal_system_operation.agents.offline_rl.common.networks import (
    NetworkSpec,
    make_actor,
    make_q_network,
    make_value_network,
)

logger = logging.getLogger(__name__)
MetricCallback = Callable[[int, Mapping[str, float]], None]
NETWORKS = ("actor", "critic", "value")
DEFAULT_NETWORK = NetworkSpec(hidden_dims=(256, 256))


@dataclass(frozen=True)
class IQLConfig:
    """Collect validated architecture, optimizer, and IQL loss parameters.

    ``actor``, ``critic``, and ``value`` describe independent networks; both
    twin Q-networks share the ``critic`` architecture. ``temperature`` is the
    inverse temperature multiplying the advantage in the actor weight.
    ``expectile`` controls how strongly ``V(s)`` favors dataset actions with
    high target-Q values. ``target_update_rate`` is Polyak's ``tau`` rather
    than TorchRL ``SoftUpdate.eps``.
    """

    observation_dim: int
    action_count: int
    actor: NetworkSpec = DEFAULT_NETWORK
    critic: NetworkSpec = DEFAULT_NETWORK
    value: NetworkSpec = DEFAULT_NETWORK
    actor_learning_rate: float = 3e-4
    critic_learning_rate: float = 3e-4
    value_learning_rate: float = 3e-4
    batch_size: int = 256
    gamma: float = 0.99
    target_update_rate: float = 0.005
    expectile: float = 0.7
    temperature: float = 3.0
    seed: int = 123
    device: str = "auto"

    def __post_init__(self) -> None:
        """Reject invalid dimensions, probabilities, and optimization settings."""

        if self.observation_dim <= 0 or self.action_count <= 1:
            raise ValueError("observation_dim must be positive and action_count greater than one.")
        for network in NETWORKS:
            if not isinstance(getattr(self, network), NetworkSpec):
                raise TypeError(f"{network} must be a NetworkSpec.")
        if self.batch_size <= 0:
            raise ValueError("batch_size must be positive.")
        if not 0 <= self.gamma <= 1:
            raise ValueError("gamma must be in [0, 1].")
        if not 0 < self.target_update_rate <= 1:
            raise ValueError("target_update_rate must be in (0, 1].")
        if not 0 < self.expectile < 1:
            raise ValueError("expectile must be in (0, 1).")
        if self.temperature <= 0:
            raise ValueError("temperature must be positive.")

    @classmethod
    def setting_names(cls) -> frozenset[str]:
        """Return keys accepted by :meth:`from_mapping` besides ``observation_dim``."""
        return frozenset(field.name for field in dataclasses.fields(cls)) - {"observation_dim"}

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any], *, observation_dim: int | None = None) -> IQLConfig:
        """Create a typed config from JSON, W&B, or checkpoint values.

        Networks may be given as :class:`NetworkSpec` or as mappings with
        ``hidden_dims``, ``activations``, and ``layer_norms``. Checkpoints saved
        before per-network specifications are converted automatically.

        Args:
            values: Configuration keys matching dataclass fields.
            observation_dim: Feature count derived from the dataset. When
                omitted, ``values`` must contain it, as checkpoint configs do.

        Returns:
            Validated immutable configuration.
        """

        config_values = _upgrade_legacy_architecture(dict(values))
        if observation_dim is not None:
            config_values["observation_dim"] = observation_dim
        unknown = set(config_values) - cls.setting_names() - {"observation_dim"}
        if unknown:
            raise ValueError(f"Unknown IQL settings: {sorted(unknown)}.")
        for network in NETWORKS:
            spec = config_values.get(network)
            if spec is None or isinstance(spec, NetworkSpec):
                continue
            try:
                config_values[network] = NetworkSpec.from_mapping(spec)
            except (KeyError, ValueError) as error:
                raise ValueError(f"Invalid {network} network: {error}") from error
        return cls(**config_values)


def _upgrade_legacy_architecture(values: dict[str, Any]) -> dict[str, Any]:
    """Convert pre-``NetworkSpec`` architecture keys to per-network mappings.

    Older checkpoints stored a shared ``hidden_dims``/``hidden_activations``/
    ``hidden_layer_norms`` architecture and optional ``actor_``/``critic_``/
    ``value_`` overrides. A network with its own widths used ReLU without
    layer normalization unless its own settings were given; otherwise it used
    the shared settings. This reproduces exactly that resolution.
    """

    suffixes = ("hidden_dims", "hidden_activations", "hidden_layer_norms")
    legacy_keys = {*suffixes, *(f"{network}_{suffix}" for network in NETWORKS for suffix in suffixes)}
    if not legacy_keys & values.keys():
        return values
    shared_dims, shared_activations, shared_norms = (tuple(values.pop(suffix, None) or ()) for suffix in suffixes)
    for network in NETWORKS:
        dims, activations, norms = (tuple(values.pop(f"{network}_{suffix}", None) or ()) for suffix in suffixes)
        if not dims:
            dims = shared_dims or DEFAULT_NETWORK.hidden_dims
            activations = activations or shared_activations
            norms = norms or shared_norms
        values[network] = {"hidden_dims": dims, "activations": activations, "layer_norms": norms}
    return values


class IQLTrainer:
    """Train and serve discrete IQL with explicit EFTSO-owned orchestration.

    TorchRL supplies the reviewed ``DiscreteIQLLoss`` implementation. This class
    owns network construction, three optimizers, target updates, batch sampling,
    observation normalization, checkpoint state, and deterministic prediction.
    It never calls an environment during gradient training.
    """

    def __init__(
        self,
        config: IQLConfig,
        *,
        normalization: NormalizationStats,
        observation_names: Sequence[str],
        dataset_hash: str | None = None,
    ) -> None:
        """Construct actor, twin critics, value network, optimizers, and targets.

        Args:
            config: Validated IQL architecture and optimization settings.
            normalization: Feature statistics fitted on training observations.
            observation_names: Exact policy-feature order. Its length must match
                ``config.observation_dim``.
            dataset_hash: Optional fingerprint stored in checkpoints to identify
                the offline dataset used for training.
        """

        if len(observation_names) != config.observation_dim:
            raise ValueError(f"Expected {config.observation_dim} observation names, received {len(observation_names)}.")
        self.config = config
        self.normalization = normalization
        self.observation_names = tuple(observation_names)
        self.dataset_hash = dataset_hash
        self.device = _resolve_device(config.device)
        _seed_everything(config.seed)

        actor = make_actor(config.observation_dim, config.action_count, config.actor)
        q_network = make_q_network(config.observation_dim, config.action_count, config.critic)
        value_network = make_value_network(config.observation_dim, config.value)
        self.loss_module = DiscreteIQLLoss(
            actor,
            q_network,
            value_network,
            action_space="categorical",
            num_qvalue_nets=2,
            loss_function="l2",
            temperature=config.temperature,
            expectile=config.expectile,
        ).to(self.device)
        self.loss_module.make_value_estimator(gamma=config.gamma)
        # TorchRL updates targets as eps * target + (1 - eps) * online.
        # The public EFTSO config uses the conventional Polyak rate tau.
        self.target_updater = SoftUpdate(self.loss_module, eps=1 - config.target_update_rate)
        self.actor_optimizer = Adam(
            self.loss_module.actor_network_params.parameters(),
            lr=config.actor_learning_rate,
        )
        self.q_optimizer = Adam(
            self.loss_module.qvalue_network_params.parameters(),
            lr=config.critic_learning_rate,
        )
        self.value_optimizer = Adam(
            self.loss_module.value_network_params.parameters(),
            lr=config.value_learning_rate,
        )
        self.step = 0

    @classmethod
    def for_dataset(
        cls,
        dataset: OfflineDataset,
        config_values: Mapping[str, Any],
        *,
        dataset_hash: str | None = None,
    ) -> IQLTrainer:
        """Construct a trainer whose interface and normalization come from a dataset.

        Args:
            dataset: Canonical transitions supplying observation dimension,
                ordered feature names, and normalization statistics.
            config_values: Algorithm settings excluding ``observation_dim``.
            dataset_hash: Optional dataset fingerprint stored in checkpoints.

        Returns:
            A fully initialized trainer; no gradient updates have run yet.
        """

        return cls(
            IQLConfig.from_mapping(config_values, observation_dim=dataset.observation_dim),
            normalization=fit_normalization(dataset.observations),
            observation_names=dataset.observation_names,
            dataset_hash=dataset_hash,
        )

    def train(
        self,
        dataset: OfflineDataset,
        *,
        n_steps: int,
        callback: MetricCallback | None = None,
        log_interval: int = 100,
        evaluation_interval: int | None = None,
        on_evaluation: Callable[[IQLTrainer, int], None] | None = None,
    ) -> list[dict[str, float]]:
        """Run a fixed number of uniformly sampled offline gradient updates.

        Sampling is with replacement over all transitions. Metrics are averaged
        over ``log_interval`` updates before being stored and forwarded to the
        callback. They stay on the training device until then, so the CPU does
        not wait for the GPU after every update.

        Args:
            dataset: Training transitions.
            n_steps: Number of minibatch gradient updates to perform.
            callback: Optional function receiving the global trainer step and
                interval-averaged metric mapping.
            log_interval: Number of updates accumulated into each history row.
            evaluation_interval: Number of updates between evaluation hooks.
            on_evaluation: Optional hook called after the optimizer step at each
                evaluation interval and once at the final step.

        Returns:
            Metric history with one dictionary per completed log interval.
            ``step`` is the cumulative update count, including prior training.
        """

        if n_steps <= 0 or log_interval <= 0:
            raise ValueError("n_steps and log_interval must be positive.")
        if (evaluation_interval is None) != (on_evaluation is None):
            raise ValueError("evaluation_interval and on_evaluation must be supplied together.")
        if evaluation_interval is not None and evaluation_interval <= 0:
            raise ValueError("evaluation_interval must be positive.")
        if dataset.actions.max() >= self.config.action_count:
            raise ValueError(f"Dataset actions exceed the configured action_count {self.config.action_count}.")
        torch_dataset = TorchTransitionDataset(dataset, self.normalization)
        if len(torch_dataset) < self.config.batch_size:
            raise ValueError(
                f"Dataset contains {len(torch_dataset)} transitions, fewer than batch size {self.config.batch_size}."
            )
        generator = torch.Generator(device="cpu").manual_seed(self.config.seed + self.step)
        history: list[dict[str, float]] = []
        accumulator: dict[str, torch.Tensor] = {}

        for local_step in range(1, n_steps + 1):
            indices = torch.randint(len(torch_dataset), (self.config.batch_size,), generator=generator)
            batch = _batch_from_indices(torch_dataset, indices, self.device)
            for name, value in self.update(batch).items():
                accumulator[name] = accumulator[name] + value if name in accumulator else value

            if local_step % log_interval == 0 or local_step == n_steps:
                interval = log_interval if local_step % log_interval == 0 else local_step % log_interval
                # One device-to-host copy per log interval instead of one per metric and update.
                sums = torch.stack(list(accumulator.values())).cpu().tolist()
                averaged = {name: value / interval for name, value in zip(accumulator, sums, strict=True)}
                if not all(np.isfinite(averaged[name]) for name in ("loss_actor", "loss_qvalue", "loss_value")):
                    raise FloatingPointError(f"Non-finite IQL loss before step {self.step}: {averaged}")
                history.append({"step": float(self.step), **averaged})
                if callback is not None:
                    callback(self.step, averaged)
                logger.info(
                    "IQL step %s: actor=%.5f q=%.5f value=%.5f",
                    self.step,
                    averaged["loss_actor"],
                    averaged["loss_qvalue"],
                    averaged["loss_value"],
                )
                accumulator.clear()
            if on_evaluation is not None and (self.step % evaluation_interval == 0 or local_step == n_steps):
                on_evaluation(self, self.step)
        return history

    def update(self, batch: TensorDict) -> dict[str, torch.Tensor]:
        """Apply one joint actor, twin-Q, and value optimization step.

        The three losses have disjoint trainable parameter groups. One backward
        pass is therefore equivalent to separate backward passes while avoiding
        repeated graph traversal. Target networks are updated only after all
        online optimizers have stepped.

        Args:
            batch: TorchRL transition batch with current observation/action and
                nested next observation, reward, done, and terminated keys.

        Returns:
            Detached scalar tensors on the training device: actor, Q, and value
            losses, policy entropy, and Q diagnostics. Finiteness is checked
            when :meth:`train` averages them.
        """

        self.actor_optimizer.zero_grad(set_to_none=True)
        self.q_optimizer.zero_grad(set_to_none=True)
        self.value_optimizer.zero_grad(set_to_none=True)

        losses = self.loss_module(batch)
        q_diagnostics = self._q_diagnostics(batch)
        total_loss = losses["loss_actor"] + losses["loss_qvalue"] + losses["loss_value"]
        total_loss.backward()

        self.actor_optimizer.step()
        self.q_optimizer.step()
        self.value_optimizer.step()
        self.target_updater.step()
        self.step += 1

        return {
            "loss_actor": losses["loss_actor"].detach(),
            "loss_qvalue": losses["loss_qvalue"].detach(),
            "loss_value": losses["loss_value"].detach(),
            "policy_entropy": losses["entropy"].detach(),
            **q_diagnostics,
        }

    @torch.no_grad()
    def _q_diagnostics(self, batch: TensorDict) -> dict[str, torch.Tensor]:
        """Summarize recorded-action Q predictions and Bellman targets.

        Predictions contain both critics evaluated at each dataset action. The
        target is the same one used by ``DiscreteIQLLoss``:
        ``reward + gamma * (1 - terminated) * V(next_observation)``. TD-error
        metrics report absolute differences across both critics and all batch
        transitions.
        """

        loss = self.loss_module
        q_tensordict = batch.select(*loss.qvalue_network.in_keys, strict=False)
        q_tensordict = loss._vmap_qvalue_networkN0(q_tensordict, loss.qvalue_network_params)
        all_action_values = q_tensordict.get(loss.tensor_keys.state_action_value)
        actions = batch.get(loss.tensor_keys.action)
        actions = actions.reshape(1, -1, 1).expand(all_action_values.shape[0], -1, 1)
        predicted_q = all_action_values.gather(-1, actions).squeeze(-1)

        next_tensordict = batch.select(
            "next",
            *loss.actor_network.in_keys,
            loss.tensor_keys.action,
            strict=False,
        )
        target_q = loss.value_estimator.value_estimate(
            next_tensordict,
            target_params=loss.target_value_network_params,
        ).squeeze(-1)
        absolute_td_error = (predicted_q - target_q.unsqueeze(0)).abs()

        return {
            "q/predicted_mean": predicted_q.mean(),
            "q/predicted_std": predicted_q.std(unbiased=False),
            "q/target_mean": target_q.mean(),
            "q/target_std": target_q.std(unbiased=False),
            "q/td_error_mean": absolute_td_error.mean(),
            "q/td_error_max": absolute_td_error.max(),
        }

    @torch.no_grad()
    def predict(self, observations: np.ndarray | Mapping[str, np.ndarray]) -> np.ndarray:
        """Normalize observations and return greedy categorical action IDs.

        Args:
            observations: Either a matrix shaped ``(batch, observation_dim)``,
                a single feature vector, or a mapping of named batched values.
                Mapping keys are reordered according to the checkpoint's
                ``observation_names``.

        Returns:
            One integer action ID per observation, shaped ``(batch,)``.
        """

        matrix = self._observation_matrix(observations)
        normalized = self.normalization.normalize(matrix)
        td = TensorDict(
            {"observation": torch.as_tensor(normalized, dtype=torch.float32, device=self.device)},
            batch_size=[normalized.shape[0]],
            device=self.device,
        )
        with self.loss_module.actor_network_params.to_module(self.loss_module.actor_network):
            distribution = self.loss_module.actor_network.get_dist(td)
        return distribution.probs.argmax(dim=-1).detach().cpu().numpy().astype(np.int64)

    def save(self, path: Path) -> Path:
        """Persist network, optimizer, normalization, and interface state.

        Args:
            path: Destination ``.pt`` file.

        Returns:
            The normalized destination path written by the checkpoint helper.
        """

        return save_checkpoint(
            path,
            {
                "config": asdict(self.config),
                "normalization": self.normalization.to_dict(),
                "observation_names": list(self.observation_names),
                "dataset_hash": self.dataset_hash,
                "step": self.step,
                "loss_module": self.loss_module.state_dict(),
                "actor_optimizer": self.actor_optimizer.state_dict(),
                "q_optimizer": self.q_optimizer.state_dict(),
                "value_optimizer": self.value_optimizer.state_dict(),
            },
        )

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        device: str | None = None,
        restore_optimizers: bool = True,
    ) -> IQLTrainer:
        """Reconstruct an inference-only or resumable trainer from a checkpoint.

        Args:
            path: Versioned IQL checkpoint, including checkpoints saved with the
                former shared-architecture config.
            device: Optional runtime-device override. If omitted, the device
                stored in the checkpoint configuration is used.
            restore_optimizers: Restore Adam states for continued training.
                Evaluation sets this false because optimizer state is unused.

        Returns:
            Trainer with restored networks, normalization, interface, and step.
        """

        payload = load_checkpoint(path, map_location="cpu")
        config_values = dict(payload["config"])
        if device is not None:
            config_values["device"] = device
        trainer = cls(
            IQLConfig.from_mapping(config_values),
            normalization=NormalizationStats.from_dict(payload["normalization"]),
            observation_names=payload["observation_names"],
            dataset_hash=payload.get("dataset_hash"),
        )
        trainer.loss_module.load_state_dict(payload["loss_module"])
        if restore_optimizers:
            trainer.actor_optimizer.load_state_dict(payload["actor_optimizer"])
            trainer.q_optimizer.load_state_dict(payload["q_optimizer"])
            trainer.value_optimizer.load_state_dict(payload["value_optimizer"])
        trainer.step = int(payload["step"])
        return trainer

    def _observation_matrix(self, observations: np.ndarray | Mapping[str, np.ndarray]) -> np.ndarray:
        """Flatten observations to ``(batch, features)`` in checkpoint order.

        Named scalar batches conventionally have shape ``(batch,)`` and are
        converted to one column. Higher-dimensional named values retain their
        batch axis and flatten remaining axes.
        """

        if isinstance(observations, Mapping):
            columns: list[np.ndarray] = []
            batch_size: int | None = None
            for name in self.observation_names:
                if name not in observations:
                    raise KeyError(f"Evaluation observation is missing '{name}'.")
                values = np.asarray(observations[name], dtype=np.float32)
                if values.ndim == 0:
                    values = values.reshape(1, 1)
                elif values.ndim == 1:
                    values = values.reshape(values.shape[0], 1)
                else:
                    values = values.reshape(values.shape[0], -1)
                if batch_size is None:
                    batch_size = values.shape[0]
                elif values.shape[0] != batch_size:
                    raise ValueError("Evaluation observation batches have different lengths.")
                columns.append(values)
            matrix = np.concatenate(columns, axis=1)
        else:
            matrix = np.asarray(observations, dtype=np.float32)
            if matrix.ndim == 1:
                matrix = matrix.reshape(1, -1)
        if matrix.ndim != 2 or matrix.shape[1] != self.config.observation_dim:
            raise ValueError(
                f"Expected observations with shape (batch, {self.config.observation_dim}), got {matrix.shape}."
            )
        return matrix


def _batch_from_indices(
    dataset: TorchTransitionDataset,
    indices: torch.Tensor,
    device: torch.device,
) -> TensorDict:
    """Gather one batch and map canonical flags to TorchRL TD0 keys.

    Only a true MDP termination disables bootstrapping. A time-limit truncation
    retains the recorded next observation and therefore continues the value
    backup.

    Args:
        dataset: Pre-normalized CPU tensors for all training transitions.
        indices: One-dimensional row indices sampled with replacement.
        device: Device on which TorchRL calculates the loss.

    Returns:
        A TorchRL batch whose batch size equals ``indices.numel()``.
    """

    observation = dataset.observations[indices].to(device)
    action = dataset.actions[indices].to(device)
    reward = dataset.rewards[indices].to(device)
    next_observation = dataset.next_observations[indices].to(device)
    terminated = dataset.terminated[indices].to(device)
    return TensorDict(
        {
            "observation": observation,
            "action": action,
            ("next", "observation"): next_observation,
            ("next", "reward"): reward,
            # Time-limit truncation intentionally does not suppress bootstrapping.
            ("next", "done"): terminated,
            ("next", "terminated"): terminated,
        },
        batch_size=[indices.numel()],
        device=device,
    )


def _resolve_device(requested: str) -> torch.device:
    """Resolve ``auto`` safely and reject unavailable explicit CUDA requests."""

    if requested == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    device = torch.device(requested)
    if device.type == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested for IQL but is not available.")
    return device


def _seed_everything(seed: int) -> None:
    """Seed Python and Torch network initialization on all available devices."""

    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
