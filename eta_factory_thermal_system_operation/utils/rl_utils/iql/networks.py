"""Neural-network factories implementing the discrete IQL function classes."""

from __future__ import annotations

from collections.abc import Sequence

import torch
from tensordict.nn import TensorDictModule
from torch import nn
from torchrl.data import Categorical
from torchrl.modules import ProbabilisticActor

ACTIVATIONS = {"relu": nn.ReLU, "silu": nn.SiLU, "tanh": nn.Tanh}


def make_mlp(
    input_dim: int,
    hidden_dims: Sequence[int],
    output_dim: int,
    hidden_activations: Sequence[str] | None = None,
    hidden_layer_norms: Sequence[bool] | None = None,
) -> nn.Sequential:
    """Build a multilayer perceptron with an unrestricted linear output.

    Actor outputs are interpreted as categorical logits, Q outputs as one value
    per discrete action, and the value-network output as a scalar. None of these
    heads should apply a final activation.

    Args:
        input_dim: Number of normalized observation features.
        hidden_dims: Width of each fully connected hidden layer.
        output_dim: Number of unrestricted output values.

    Returns:
        Sequential network mapping ``(..., input_dim)`` to
        ``(..., output_dim)``.
    """

    if input_dim <= 0 or output_dim <= 0 or any(width <= 0 for width in hidden_dims):
        raise ValueError("Network dimensions must be positive.")
    activations = hidden_activations if hidden_activations is not None else ["relu"] * len(hidden_dims)
    layer_norms = hidden_layer_norms if hidden_layer_norms is not None else [False] * len(hidden_dims)
    if len(activations) != len(hidden_dims) or len(layer_norms) != len(hidden_dims):
        raise ValueError("Each hidden layer needs one activation and layer-norm setting.")
    layers: list[nn.Module] = []
    previous = input_dim
    for width, activation, layer_norm in zip(hidden_dims, activations, layer_norms, strict=True):
        if activation not in ACTIVATIONS:
            raise ValueError(f"Unsupported activation: {activation}")
        layers.append(nn.Linear(previous, width))
        if layer_norm:
            layers.append(nn.LayerNorm(width))
        layers.append(ACTIVATIONS[activation]())
        previous = width
    layers.append(nn.Linear(previous, output_dim))
    return nn.Sequential(*layers)


def make_actor(
    observation_dim: int,
    action_count: int,
    hidden_dims: Sequence[int],
    hidden_activations: Sequence[str] | None = None,
    hidden_layer_norms: Sequence[bool] | None = None,
) -> ProbabilisticActor:
    """Create the categorical actor used for advantage-weighted cloning.

    The returned TorchRL actor maps the normalized ``observation`` tensor to
    logits and exposes a ``Categorical`` distribution under the integer
    ``action`` interface expected by ``DiscreteIQLLoss``.

    Args:
        observation_dim: Number of input features.
        action_count: Number of discrete joint actions.
        hidden_dims: Hidden-layer widths.

    Returns:
        TorchRL actor that reads ``observation`` and writes sampled ``action``
        plus its log probability.
    """

    logits_module = TensorDictModule(
        make_mlp(observation_dim, hidden_dims, action_count, hidden_activations, hidden_layer_norms),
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


def make_q_network(
    observation_dim: int,
    action_count: int,
    hidden_dims: Sequence[int],
    hidden_activations: Sequence[str] | None = None,
    hidden_layer_norms: Sequence[bool] | None = None,
) -> TensorDictModule:
    """Create one discrete Q-network producing values for every action ID.

    TorchRL clones this template to obtain the configured twin critics. During
    IQL training only the value associated with the recorded dataset action is
    gathered for Bellman regression.

    Returns:
        TensorDict module mapping ``observation`` to one
        ``state_action_value`` per discrete action.
    """

    return TensorDictModule(
        make_mlp(observation_dim, hidden_dims, action_count, hidden_activations, hidden_layer_norms),
        in_keys=["observation"],
        out_keys=["state_action_value"],
    )


def make_value_network(
    observation_dim: int,
    hidden_dims: Sequence[int],
    hidden_activations: Sequence[str] | None = None,
    hidden_layer_norms: Sequence[bool] | None = None,
) -> TensorDictModule:
    """Create the scalar state-value network optimized by expectile regression.

    Returns:
        TensorDict module mapping each ``observation`` to one ``state_value``.
    """

    return TensorDictModule(
        make_mlp(observation_dim, hidden_dims, 1, hidden_activations, hidden_layer_norms),
        in_keys=["observation"],
        out_keys=["state_value"],
    )
