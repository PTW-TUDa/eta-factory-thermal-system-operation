"""Neural-network factories implementing the discrete IQL function classes."""

from __future__ import annotations

from collections.abc import Sequence

import torch
from tensordict.nn import TensorDictModule
from torch import nn
from torchrl.data import Categorical
from torchrl.modules import ProbabilisticActor


def make_mlp(input_dim: int, hidden_dims: Sequence[int], output_dim: int) -> nn.Sequential:
    """Build a ReLU multilayer perceptron with an unrestricted linear output.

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
    layers: list[nn.Module] = []
    previous = input_dim
    for width in hidden_dims:
        layers.extend((nn.Linear(previous, width), nn.ReLU()))
        previous = width
    layers.append(nn.Linear(previous, output_dim))
    return nn.Sequential(*layers)


def make_actor(observation_dim: int, action_count: int, hidden_dims: Sequence[int]) -> ProbabilisticActor:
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
        make_mlp(observation_dim, hidden_dims, action_count),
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


def make_q_network(observation_dim: int, action_count: int, hidden_dims: Sequence[int]) -> TensorDictModule:
    """Create one discrete Q-network producing values for every action ID.

    TorchRL clones this template to obtain the configured twin critics. During
    IQL training only the value associated with the recorded dataset action is
    gathered for Bellman regression.

    Returns:
        TensorDict module mapping ``observation`` to one
        ``state_action_value`` per discrete action.
    """

    return TensorDictModule(
        make_mlp(observation_dim, hidden_dims, action_count),
        in_keys=["observation"],
        out_keys=["state_action_value"],
    )


def make_value_network(observation_dim: int, hidden_dims: Sequence[int]) -> TensorDictModule:
    """Create the scalar state-value network optimized by expectile regression.

    Returns:
        TensorDict module mapping each ``observation`` to one ``state_value``.
    """

    return TensorDictModule(
        make_mlp(observation_dim, hidden_dims, 1),
        in_keys=["observation"],
        out_keys=["state_value"],
    )
