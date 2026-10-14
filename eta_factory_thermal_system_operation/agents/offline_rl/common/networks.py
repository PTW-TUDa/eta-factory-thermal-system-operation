"""Network specifications and factories shared by discrete offline-RL agents."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import torch
from tensordict.nn import TensorDictModule
from torch import nn
from torchrl.data import Categorical
from torchrl.modules import ProbabilisticActor

ACTIVATIONS = {"relu": nn.ReLU, "silu": nn.SiLU, "tanh": nn.Tanh}


@dataclass(frozen=True)
class NetworkSpec:
    """Describe the hidden layers of one multilayer perceptron.

    Width, activation, and layer normalization are set per hidden layer. Empty
    ``activations`` default to ReLU and empty ``layer_norms`` to no
    normalization. Layer normalization is applied between the linear layer and
    its activation.
    """

    hidden_dims: tuple[int, ...]
    activations: tuple[str, ...] = ()
    layer_norms: tuple[bool, ...] = ()

    def __post_init__(self) -> None:
        """Fill per-layer defaults and reject invalid architectures."""
        hidden_dims = tuple(self.hidden_dims)
        activations = tuple(self.activations) or ("relu",) * len(hidden_dims)
        layer_norms = tuple(self.layer_norms) or (False,) * len(hidden_dims)
        if not hidden_dims or any(not isinstance(width, int) or width <= 0 for width in hidden_dims):
            raise ValueError(f"hidden_dims must contain positive integer widths, got {hidden_dims}.")
        if len(activations) != len(hidden_dims) or len(layer_norms) != len(hidden_dims):
            raise ValueError("Each hidden layer needs one activation and one layer-norm setting.")
        unknown = set(activations) - ACTIVATIONS.keys()
        if unknown:
            raise ValueError(f"Unsupported activations {sorted(unknown)}; choose from {sorted(ACTIVATIONS)}.")
        if any(not isinstance(enabled, bool) for enabled in layer_norms):
            raise ValueError("layer_norms must contain booleans.")
        object.__setattr__(self, "hidden_dims", hidden_dims)
        object.__setattr__(self, "activations", activations)
        object.__setattr__(self, "layer_norms", layer_norms)

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> NetworkSpec:
        """Create a specification from JSON, W&B, or checkpoint values."""
        unknown = set(values) - {"hidden_dims", "activations", "layer_norms"}
        if unknown:
            raise ValueError(f"Unknown network settings: {sorted(unknown)}.")
        return cls(
            hidden_dims=tuple(values["hidden_dims"]),
            activations=tuple(values.get("activations", ())),
            layer_norms=tuple(values.get("layer_norms", ())),
        )

    def describe(self) -> str:
        """Return a compact label such as ``100 relu, 150 tanh+ln`` for dashboards."""
        return ", ".join(
            f"{width} {activation}{'+ln' if layer_norm else ''}"
            for width, activation, layer_norm in zip(self.hidden_dims, self.activations, self.layer_norms, strict=True)
        )


def make_mlp(input_dim: int, spec: NetworkSpec, output_dim: int) -> nn.Sequential:
    """Build a multilayer perceptron with an unrestricted linear output.

    Actor outputs are interpreted as categorical logits, Q outputs as one value
    per discrete action, and the value-network output as a scalar. None of these
    heads should apply a final activation.
    """

    if input_dim <= 0 or output_dim <= 0:
        raise ValueError("Network input and output dimensions must be positive.")
    layers: list[nn.Module] = []
    previous = input_dim
    for width, activation, layer_norm in zip(spec.hidden_dims, spec.activations, spec.layer_norms, strict=True):
        layers.append(nn.Linear(previous, width))
        if layer_norm:
            layers.append(nn.LayerNorm(width))
        layers.append(ACTIVATIONS[activation]())
        previous = width
    layers.append(nn.Linear(previous, output_dim))
    return nn.Sequential(*layers)


def make_actor(observation_dim: int, action_count: int, spec: NetworkSpec) -> ProbabilisticActor:
    """Create a categorical actor reading ``observation`` and writing ``action``.

    The TorchRL actor exposes a ``Categorical`` distribution over integer
    action IDs and returns the sampled action's log probability.
    """

    logits_module = TensorDictModule(
        make_mlp(observation_dim, spec, action_count),
        in_keys=["observation"],
        out_keys=["logits"],
    )
    return ProbabilisticActor(
        module=logits_module,
        in_keys=["logits"],
        out_keys=["action"],
        spec=Categorical(action_count),
        distribution_class=torch.distributions.Categorical,
        return_log_prob=True,
    )


def make_q_network(observation_dim: int, action_count: int, spec: NetworkSpec) -> TensorDictModule:
    """Create a discrete Q-network writing one ``state_action_value`` per action ID."""

    return TensorDictModule(
        make_mlp(observation_dim, spec, action_count),
        in_keys=["observation"],
        out_keys=["state_action_value"],
    )


def make_value_network(observation_dim: int, spec: NetworkSpec) -> TensorDictModule:
    """Create a scalar state-value network writing ``state_value``."""

    return TensorDictModule(
        make_mlp(observation_dim, spec, 1),
        in_keys=["observation"],
        out_keys=["state_value"],
    )
