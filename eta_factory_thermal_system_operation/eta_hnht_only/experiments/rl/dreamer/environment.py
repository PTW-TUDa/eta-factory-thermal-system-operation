from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import gymnasium as gym
import numpy as np
from eta_ctrl.common import CallbackEnvironment
from eta_ctrl.config import Config, ConfigRun
from gymnasium import spaces

if TYPE_CHECKING:
    from collections.abc import Mapping

    from eta_ctrl.envs import BaseEnv
    from eta_ctrl.util.type_annotations import Path as EtaPath


DREAMER_ENV_ID = "eta-hnht-dreamer-v0"


class DreamerObservationWrapper(gym.wrappers.FlattenObservation):
    """Flatten HNHT dictionary observations into Dreamer's 1-D float32 vector."""

    def __init__(self, env: gym.Env) -> None:
        source_space = env.observation_space
        if not isinstance(source_space, spaces.Dict):
            raise TypeError(f"Dreamer expects an HNHT dictionary observation space, got {source_space!r}.")

        self.observation_names = tuple(source_space.spaces)
        super().__init__(env)

        flattened_space = self.observation_space
        if not isinstance(flattened_space, spaces.Box) or len(flattened_space.shape) != 1:
            raise TypeError(f"Dreamer requires a one-dimensional Box observation space, got {flattened_space!r}.")

        self.observation_space = spaces.Box(
            low=np.asarray(flattened_space.low, dtype=np.float32),
            high=np.asarray(flattened_space.high, dtype=np.float32),
            dtype=np.float32,
        )

    def observation(self, observation: dict[str, Any]) -> np.ndarray:
        flattened = super().observation(observation)
        return np.asarray(flattened, dtype=np.float32)


def load_experiment_config(
    *,
    root_path: EtaPath,
    config_name: str,
    config_relpath: EtaPath,
    config_overwrite: Mapping[str, Any] | None = None,
) -> Config:
    """Load the ETA Ctrl configuration used by the Dreamer experiment."""
    return Config.from_file(
        root_path=root_path,
        config_name=config_name,
        config_relpath=config_relpath,
        overwrite=config_overwrite,
    )


def make_env_context(
    *,
    root_path: EtaPath,
    config_name: str,
    config_relpath: EtaPath,
    config_overwrite: Mapping[str, Any] | None,
    series_name: str,
    run_name: str,
    training: bool,
    write_interface: bool,
) -> dict[str, Any]:
    """Create the serializable environment configuration passed to RLlib."""
    return {
        "root_path": str(root_path),
        "config_name": config_name,
        "config_relpath": str(config_relpath),
        "config_overwrite": dict(config_overwrite or {}),
        "series_name": series_name,
        "run_name": run_name,
        "training": training,
        "write_interface": write_interface,
    }


def make_hnht_dreamer_env(env_context: Mapping[str, Any]) -> DreamerObservationWrapper:
    """Construct one unvectorized HNHT environment for RLlib DreamerV3."""
    config = load_experiment_config(
        root_path=env_context["root_path"],
        config_name=env_context["config_name"],
        config_relpath=env_context["config_relpath"],
        config_overwrite=env_context.get("config_overwrite"),
    )
    config_run = ConfigRun(
        series=env_context["series_name"],
        name=env_context["run_name"],
        description="DreamerV3 experiment",
        root_path=config.root_path,
        results_path=config.results_path,
        scenarios_path=config.scenarios_path,
    )
    config_run.create_results_folders()

    env_class = config.setup.environment_class
    config_run.set_env_info(env_class)
    env_settings = copy.copy(config.settings.environment)
    verbose = env_settings.pop("verbose", config.settings.verbose)
    env_settings["fmu_parameters_path"] = _resolve_existing_path(
        env_settings["fmu_parameters_path"],
        relative_to=config.root_path,
    )
    env_id = int(getattr(env_context, "vector_index", 0)) + 1
    env: BaseEnv = env_class(
        env_id=env_id,
        config_run=config_run,
        verbose=verbose,
        callback=CallbackEnvironment(config.settings.plot_interval),
        seed=config.settings.seed,
        training=bool(env_context["training"]),
        **env_settings,
    )
    wrapped_env = DreamerObservationWrapper(env)

    if env_context.get("write_interface", False):
        write_interface_manifest(
            wrapped_env,
            path=interface_manifest_path(config, env_context["series_name"], env_context["run_name"]),
            state_file_relpath=config.state_file_relpath,
            action_space_map=env_settings["action_space_map"],
        )

    return wrapped_env


def _resolve_existing_path(path: str | Path, *, relative_to: Path) -> Path:
    """Resolve repository-relative config paths when Ray changes the trial working directory."""
    configured_path = Path(path)
    if configured_path.is_absolute():
        return configured_path

    for base_path in (relative_to, *relative_to.parents):
        candidate = base_path / configured_path
        if candidate.exists():
            return candidate.resolve()
    raise FileNotFoundError(f"Configured path does not exist relative to the repository: {configured_path}")


def describe_action_space(action_space: spaces.Space) -> dict[str, Any]:
    """Return a JSON-serializable action-space description for validation."""
    if isinstance(action_space, spaces.Discrete):
        return {"type": "Discrete", "n": int(action_space.n)}
    if isinstance(action_space, spaces.Box):
        return {
            "type": "Box",
            "shape": list(action_space.shape),
            "low": np.asarray(action_space.low).tolist(),
            "high": np.asarray(action_space.high).tolist(),
            "dtype": str(action_space.dtype),
        }
    raise TypeError(f"DreamerV3 does not support the configured action space {action_space!r}.")


def describe_interface(
    env: DreamerObservationWrapper,
    *,
    state_file_relpath: Path,
    action_space_map: str,
) -> dict[str, Any]:
    """Describe the observation/action contract needed to reuse a checkpoint."""
    return {
        "state_file_relpath": state_file_relpath.as_posix(),
        "observation_names": list(env.observation_names),
        "observation_size": int(env.observation_space.shape[0]),
        "observation_dtype": str(env.observation_space.dtype),
        "action_space_map": action_space_map,
        "action_space": describe_action_space(env.action_space),
    }


def interface_manifest_path(config: Config, series_name: str, run_name: str) -> Path:
    """Return the interface-manifest path next to the normal ETA Ctrl run artifacts."""
    return config.results_path / series_name / f"{run_name}_dreamer_interface.json"


def write_interface_manifest(
    env: DreamerObservationWrapper,
    *,
    path: Path,
    state_file_relpath: Path,
    action_space_map: str,
) -> None:
    """Persist the exact observation and action contract used for training."""
    path.parent.mkdir(parents=True, exist_ok=True)
    interface = describe_interface(
        env,
        state_file_relpath=state_file_relpath,
        action_space_map=action_space_map,
    )
    path.write_text(json.dumps(interface, indent=2), encoding="utf-8")


def validate_interface(
    env: DreamerObservationWrapper,
    *,
    manifest_path: Path,
    state_file_relpath: Path,
    action_space_map: str,
) -> None:
    """Fail before evaluation if its environment differs from the trained interface."""
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Dreamer interface manifest not found: {manifest_path}")

    expected = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual = describe_interface(
        env,
        state_file_relpath=state_file_relpath,
        action_space_map=action_space_map,
    )
    if actual != expected:
        raise ValueError(
            "The Dreamer evaluation interface differs from the training interface. "
            f"Expected {expected!r}, got {actual!r}."
        )


def extract_dreamer_action(action_output: Any, action_space: spaces.Space) -> int | np.ndarray:
    """Convert an RLModule action batch into the single action expected by HNHT."""
    action_array = np.asarray(action_output)

    if isinstance(action_space, spaces.Discrete):
        if action_array.size == 1:
            action = int(action_array.reshape(-1)[0])
        elif action_array.shape[-1] == action_space.n:
            action = int(np.argmax(action_array.reshape(-1, action_space.n)[0]))
        else:
            raise ValueError(f"Cannot interpret Dreamer discrete action with shape {action_array.shape}.")
        if not action_space.contains(action):
            raise ValueError(f"Dreamer produced action {action}, outside {action_space!r}.")
        return action

    if isinstance(action_space, spaces.Box):
        expected_size = int(np.prod(action_space.shape))
        if action_array.size != expected_size:
            raise ValueError(f"Cannot reshape Dreamer action with shape {action_array.shape} to {action_space.shape}.")
        action = action_array.reshape(action_space.shape).astype(action_space.dtype, copy=False)
        return np.clip(action, action_space.low, action_space.high)

    raise TypeError(f"DreamerV3 does not support action space {action_space!r}.")
