from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ray.rllib.algorithms.dreamerv3 import DreamerV3Config

if TYPE_CHECKING:
    from eta_ctrl.config import Config


RUNNER_SETTING_NAMES = {"checkpoint_frequency_iterations", "seed", "verbose"}
TRAINING_SETTING_NAMES = {
    "model_size",
    "training_ratio",
    "batch_size_B",
    "batch_length_T",
    "horizon_H",
    "gamma",
    "world_model_lr",
    "actor_lr",
    "critic_lr",
    "symlog_obs",
    "use_float16",
}


def build_dreamer_config(
    config: Config,
    *,
    env_id: str,
    env_config: dict[str, Any],
) -> DreamerV3Config:
    """Translate the explicit Dreamer settings from ETA Ctrl into RLlib."""
    if config.settings.n_environments != 1:
        raise ValueError("The initial Dreamer integration supports exactly one local simulation environment.")

    agent_settings = dict(config.settings.agent)
    replay_buffer_capacity = int(agent_settings.pop("replay_buffer_capacity"))
    unknown_settings = set(agent_settings).difference(TRAINING_SETTING_NAMES | RUNNER_SETTING_NAMES)
    if unknown_settings:
        names = ", ".join(sorted(unknown_settings))
        raise ValueError(f"Unsupported Dreamer agent settings: {names}")

    training_settings = {name: agent_settings[name] for name in TRAINING_SETTING_NAMES if name in agent_settings}
    training_settings["replay_buffer_config"] = {
        "type": "EpisodeReplayBuffer",
        "capacity": replay_buffer_capacity,
    }

    return (
        DreamerV3Config()
        .framework("torch")
        .environment(env=env_id, env_config=env_config, disable_env_checking=True)
        .env_runners(num_env_runners=0, num_envs_per_env_runner=1)
        .learners(num_learners=0, num_gpus_per_learner=0)
        .debugging(seed=config.settings.seed, log_level="INFO")
        .training(**training_settings)
    )
