from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import ray
import torch
import tree
from ray import tune
from ray.rllib.algorithms.dreamerv3 import DreamerV3
from ray.rllib.core import DEFAULT_MODULE_ID
from ray.rllib.core.columns import Columns
from ray.rllib.core.rl_module.multi_rl_module import MultiRLModule
from ray.rllib.utils.metrics import ENV_RUNNER_RESULTS, NUM_ENV_STEPS_SAMPLED_LIFETIME

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.dreamer.dreamer_config import (
    build_dreamer_config,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.dreamer.environment import (
    DREAMER_ENV_ID,
    DreamerObservationWrapper,
    describe_action_space,
    extract_dreamer_action,
    interface_manifest_path,
    load_experiment_config,
    make_env_context,
    make_hnht_dreamer_env,
    validate_interface,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from eta_ctrl.util.type_annotations import Path as EtaPath
    from ray.tune.callback import Callback


@dataclass(frozen=True)
class DreamerEvaluationResult:
    """Small evaluation summary; detailed KPIs remain produced by the HNHT environment."""

    episode_returns: tuple[float, ...]
    episode_lengths: tuple[int, ...]


def run_dreamer_training(
    *,
    root_path: EtaPath,
    config_name: str,
    config_relpath: EtaPath,
    config_overwrite: Mapping[str, Any] | None,
    series_name: str,
    run_name: str,
    callbacks: Sequence[Callback] | None = None,
) -> Path:
    """Train DreamerV3 through Ray Tune and return the final checkpoint path."""
    config = load_experiment_config(
        root_path=root_path,
        config_name=config_name,
        config_relpath=config_relpath,
        config_overwrite=config_overwrite,
    )
    if config.settings.n_episodes_learn is None:
        raise ValueError("Dreamer training requires 'n_episodes_learn'.")

    env_context = make_env_context(
        root_path=root_path,
        config_name=config_name,
        config_relpath=config_relpath,
        config_overwrite=config_overwrite,
        series_name=series_name,
        run_name=run_name,
        training=True,
        write_interface=True,
    )
    tune.register_env(DREAMER_ENV_ID, make_hnht_dreamer_env)
    dreamer_config = build_dreamer_config(config, env_id=DREAMER_ENV_ID, env_config=env_context)

    total_timesteps = int(
        config.settings.n_episodes_learn * config.settings.episode_duration / config.settings.sampling_time
    )
    checkpoint_frequency = int(config.settings.agent["checkpoint_frequency_iterations"])

    # HNHT currently contains repository-relative data paths. Keep Ray workers in
    # the invoking project directory instead of changing into their Tune trial dir.
    os.environ["RAY_CHDIR_TO_TRIAL_DIR"] = "0"
    ray.init(include_dashboard=False, ignore_reinit_error=True)
    try:
        result_grid = tune.Tuner(
            DreamerV3,
            param_space=dreamer_config,
            run_config=tune.RunConfig(
                storage_path=str(config.results_path),
                name=series_name,
                stop={f"{ENV_RUNNER_RESULTS}/{NUM_ENV_STEPS_SAMPLED_LIFETIME}": total_timesteps},
                checkpoint_config=tune.CheckpointConfig(
                    checkpoint_frequency=checkpoint_frequency,
                    checkpoint_at_end=True,
                ),
                callbacks=list(callbacks or []),
                verbose=1,
            ),
            tune_config=tune.TuneConfig(
                num_samples=1,
                trial_name_creator=lambda _trial: run_name,
                trial_dirname_creator=lambda _trial: run_name,
            ),
        ).fit()
    finally:
        ray.shutdown()

    result = result_grid[0]
    if result.error is not None:
        raise RuntimeError("DreamerV3 training failed.") from result.error
    if result.checkpoint is None:
        raise RuntimeError("DreamerV3 training completed without a checkpoint.")
    return Path(result.checkpoint.path)


def find_latest_checkpoint(run_results_path: Path) -> Path:
    """Find the newest Tune checkpoint for one named Dreamer run."""
    checkpoints = [path for path in run_results_path.glob("checkpoint_*") if path.is_dir()]
    if not checkpoints:
        raise FileNotFoundError(f"No Dreamer checkpoint found below {run_results_path}.")
    return max(checkpoints, key=lambda path: path.stat().st_mtime)


def load_dreamer_module(checkpoint_path: Path):
    """Load only the recurrent Dreamer RLModule, without constructing a training environment."""
    module_checkpoint = checkpoint_path / "learner_group" / "learner" / "rl_module"
    if not module_checkpoint.is_dir():
        raise FileNotFoundError(f"Dreamer RLModule checkpoint not found: {module_checkpoint}")
    modules = MultiRLModule.from_checkpoint(module_checkpoint)
    module = modules[DEFAULT_MODULE_ID]
    module.eval()
    return module


def _validate_module_spaces(module, env: DreamerObservationWrapper) -> None:
    module_observation_space = module.observation_space
    if module_observation_space.shape != env.observation_space.shape:
        raise ValueError(
            "The checkpoint observation shape does not match the evaluation environment: "
            f"{module_observation_space.shape} != {env.observation_space.shape}."
        )
    if describe_action_space(module.action_space) != describe_action_space(env.action_space):
        raise ValueError("The checkpoint action space does not match the evaluation environment.")


def _evaluate_episode(module, env: DreamerObservationWrapper, *, seed: int | None) -> tuple[float, int]:
    observation, _info = env.reset(seed=seed)
    states = tree.map_structure(lambda state: state.unsqueeze(0), module.get_initial_state())
    is_first = 1.0
    episode_return = 0.0
    episode_length = 0
    terminated = truncated = False

    while not terminated and not truncated:
        batch = {
            Columns.STATE_IN: states,
            Columns.OBS: torch.as_tensor(observation, dtype=torch.float32).reshape(1, 1, -1),
            "is_first": torch.tensor([is_first], dtype=torch.float32),
        }
        with torch.no_grad():
            outputs = module.forward_inference(batch)

        action_output = outputs[Columns.ACTIONS].detach().cpu().numpy()
        action = extract_dreamer_action(action_output, env.action_space)
        states = outputs[Columns.STATE_OUT]
        observation, reward, terminated, truncated, _info = env.step(action)
        episode_return += float(reward)
        episode_length += 1
        is_first = 0.0

    return episode_return, episode_length


def run_dreamer_evaluation(
    *,
    root_path: EtaPath,
    config_name: str,
    config_relpath: EtaPath,
    config_overwrite: Mapping[str, Any] | None,
    series_name: str,
    run_name: str,
    checkpoint_path: Path | None = None,
) -> DreamerEvaluationResult:
    """Evaluate a restored Dreamer module on the configured HNHT episode(s)."""
    config = load_experiment_config(
        root_path=root_path,
        config_name=config_name,
        config_relpath=config_relpath,
        config_overwrite=config_overwrite,
    )
    if config.settings.n_episodes_play is None:
        raise ValueError("Dreamer evaluation requires 'n_episodes_play'.")

    if checkpoint_path is None:
        checkpoint_path = find_latest_checkpoint(config.results_path / series_name / run_name)
    module = load_dreamer_module(checkpoint_path)

    env_context = make_env_context(
        root_path=root_path,
        config_name=config_name,
        config_relpath=config_relpath,
        config_overwrite=config_overwrite,
        series_name=series_name,
        run_name=run_name,
        training=False,
        write_interface=False,
    )
    env = make_hnht_dreamer_env(env_context)
    try:
        validate_interface(
            env,
            manifest_path=interface_manifest_path(config, series_name, run_name),
            state_file_relpath=config.state_file_relpath,
            action_space_map=config.settings.environment["action_space_map"],
        )
        _validate_module_spaces(module, env)

        episode_returns = []
        episode_lengths = []
        for episode_index in range(config.settings.n_episodes_play):
            episode_return, episode_length = _evaluate_episode(
                module,
                env,
                seed=None if config.settings.seed is None else config.settings.seed + episode_index,
            )
            episode_returns.append(episode_return)
            episode_lengths.append(episode_length)
    finally:
        env.close()

    return DreamerEvaluationResult(tuple(episode_returns), tuple(episode_lengths))
