from __future__ import annotations

import inspect
import json
import logging
import numbers
import os
import pathlib
import re
from collections import defaultdict
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import torch as th
import yaml
from eta_ctrl import EtaCtrl
from eta_ctrl.common import LinearSchedule
from eta_ctrl.config import Config
from pydantic import BaseModel
from wandb.integration.sb3 import WandbCallback

import wandb
from eta_factory_thermal_system_operation.paths import WANDB_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.action_masks import MaskableEtaCtrl

log = logging.getLogger(__name__)


def cfg_to_dict(obj: Any) -> Any:
    """Convert ETA Ctrl's Pydantic config and nested values into W&B-compatible data."""
    if isinstance(obj, Config):
        obj = obj.model_dump(
            exclude={
                "settings": {
                    "environment": {"scenario_manager", "state_config"},
                },
            },
        )
    elif isinstance(obj, BaseModel):
        obj = obj.model_dump()
    if isinstance(obj, Mapping):
        return {key: cfg_to_dict(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [cfg_to_dict(value) for value in obj]
    if isinstance(obj, type):
        return f"{obj.__module__}.{obj.__qualname__}"
    if hasattr(obj, "__slots__"):
        return {k: cfg_to_dict(getattr(obj, k)) for k in obj.__slots__ if k != "__weakref__" and hasattr(obj, k)}
    if hasattr(obj, "__fspath__"):
        return str(obj)
    return obj


class EtaCtrlWandbCallback(WandbCallback):
    """
    Callback for wandb (w&b) for use with EtaCtrl runs.

    :param EtaCtrl_instance: Instance of EtaCtrl to obtain configuration.
    :param project: Name of the wandb project.
    :param entity: (optional) wandb entity (your team name or username).
    :param series_name: Name of the series for grouping runs and log directory on local machine.
    :param run_name: Name of the specific run.
    :param tags: (optional) list of tags to attach to the run (e.g. 'test' for test runs).
    :param gradient_save_freq: Frequency of gradient saving.
    :param verbose: Verbosity level.

    Wandb Logs from the environment are aggregated across all vectorized envs and logged to W&B.

    """

    def __init__(
        self,
        *,
        config: Config,
        project: str,
        entity: str | None = None,
        series_name: str = "sb3",
        run_name: str = "experiment_1",
        tags: list[str] | None = None,
        gradient_save_freq: int = 10,
        verbose: int = 0,
    ) -> None:
        self.config = config
        self.project = project
        self.entity = entity
        self.series_name = series_name
        self.run_name = run_name
        self.tags = tags
        self.gradient_save_freq = gradient_save_freq
        self.verbose = verbose

        WANDB_ROOT.mkdir(parents=True, exist_ok=True)

        self.run = wandb.init(
            project=self.project,
            entity=self.entity,
            config=cfg_to_dict(self.config),
            sync_tensorboard=True,
            name=f"{self.series_name}/{self.run_name}",
            dir=str(WANDB_ROOT),
            save_code=True,
            reinit="finish_previous",
            tags=self.tags,
        )

        super().__init__(
            verbose=self.verbose,
            gradient_save_freq=self.gradient_save_freq,
            log="all",
        )

    def _init_callback(self):
        # Log Environment Source Artifact
        try:
            env_class = self.config.setup.environment_class
            env_file_path = inspect.getfile(env_class)
            artifact = wandb.Artifact(name=env_class.__name__, type="env")
            artifact.add_file(env_file_path)
            self.run.log_artifact(artifact)
        except Exception:
            log.debug("Could not attach environment file to wandb artifact.", exc_info=True)

        super()._init_callback()

    def _extract_numeric_metrics_and_units(
        self,
        obj: dict,
        prefix: str = "",
    ) -> tuple[dict[str, float], dict[str, str]]:
        """
        Flatten nested summary dicts.

        """
        metrics: dict[str, float] = {}
        units: dict[str, str] = {}

        if not isinstance(obj, dict):
            return metrics, units

        for key, value in obj.items():
            path = f"{prefix}/{key}" if prefix else key

            # Direct numeric leaf
            if isinstance(value, numbers.Number):
                metrics[path] = float(value)
                continue

            # Structured metric leaf: {"value": ..., "unit": ...}
            if isinstance(value, dict) and "value" in value and isinstance(value["value"], numbers.Number):
                metrics[path] = float(value["value"])
                unit = value.get("unit")
                if isinstance(unit, str) and unit:
                    units[path] = unit
                continue

            # Nested dict: recurse
            if isinstance(value, dict):
                sub_metrics, sub_units = self._extract_numeric_metrics_and_units(value, path)
                metrics.update(sub_metrics)
                units.update(sub_units)

        return metrics, units

    def _format_metric_name(self, path: str, unit: str | None) -> str:
        """
        Return a Weights & Biases metric name for a rollout metric aggregated as a mean.
        If a unit is supplied, it is included in square brackets immediately after the path.

        Parameters
        ----------
        path : str
        unit : str | None
        Returns: str Formatted metric name suitable for W&B, either
        """

        if unit:
            return f"rollout/{path}_mean[{unit}]"
        return f"rollout/{path}_mean"

    def _on_rollout_end(self) -> None:
        try:
            # One returned item per env; each item is the list popped from that env
            all_env_summaries = self.training_env.env_method("pop_wandb_episode_summaries")

            # Flatten: list[list[dict]] -> list[dict]
            summaries: list[dict] = []
            for env_summaries in all_env_summaries:
                if isinstance(env_summaries, list):
                    summaries.extend([s for s in env_summaries if isinstance(s, dict) and s])

            if not summaries:
                return

            grouped: defaultdict[str, list[float]] = defaultdict(list)
            path_units: dict[str, str] = {}

            for summary in summaries:
                flat_metrics, flat_units = self._extract_numeric_metrics_and_units(summary)

                for path, value in flat_metrics.items():
                    grouped[path].append(value)

                # Keep first seen unit and warn on mismatch
                for path, unit in flat_units.items():
                    if path in path_units and path_units[path] != unit:
                        log.warning(
                            "Unit mismatch for metric '%s': '%s' vs '%s'. Using first unit for logging name.",
                            path,
                            path_units[path],
                            unit,
                        )
                    else:
                        path_units.setdefault(path, unit)

            aggregated: dict[str, float] = {}
            for path, values in grouped.items():
                if not values:
                    continue

                metric_name = self._format_metric_name(path, path_units.get(path))
                aggregated[metric_name] = sum(values) / len(values)

            if aggregated:
                wandb.log(aggregated)

        except Exception:
            log.warning("Could not log wandb logs.", exc_info=True)

    def _on_training_end(self) -> None:
        # no call on super() required as model saving is done by eta-ctrl
        try:
            self.run.finish()
        except Exception:
            log.debug("Error finishing wandb run.", exc_info=True)


class WandbSweep:
    """class to run wandb sweeps with `EtaCtrl` agents.

    This class accepts a sweep configuration (dict or path to YAML/JSON) and a
    EtaCtrl experiment configuration for training and evaluation.

    :param root_path: Root path for the EtaCtrl experiment.
    :param ctrl_config_name: Name of the EtaCtrl configuration to use.
    :param ctrl_config_overwrite_learn: Configuration overwrite for the learning experiment.
    :param ctrl_config_overwrite_play: Configuration overwrite for the evaluation experiment.
    :param sweep_config: Sweep configuration as dict or path to YAML/JSON file.
    :param project: Name of the wandb project.
    :param entity: (optional) wandb entity (your team name or username).
    :param relpath_config: Relative path to the configuration directory.
    :param series_name: Name of the series for grouping runs and log directory on local machine
    :param tags: (optional) list of tags to attach to the run ('sweep' is also set as default).
    :param hyperparameter_naming: If True, the run names will include hyperparameter values instead of numbers.
    """

    ctrl_class = EtaCtrl

    def __init__(  # noqa: PLR0913
        self,
        *,
        root_path: str | os.PathLike,
        ctrl_config_name: str,
        ctrl_config_overwrite_learn: Mapping[str, Any] | None = None,
        ctrl_config_overwrite_play: Mapping[str, Any] | None = None,
        sweep_config: str,
        project: str,
        entity: str | None = None,
        relpath_config: str | pathlib.Path = "config/",
        series_name: str = "sweep",
        tags: list[str] | None = None,
        hyperparameter_naming: bool = False,
    ) -> None:
        # defie experiment specific attributes
        if tags is None:
            tags = ["sweep"]
        elif "sweep" not in tags:
            tags = [*tags, "sweep"]

        self.root_path = pathlib.Path(root_path)
        self.ctrl_config_name = ctrl_config_name
        self.ctrl_config_overwrite_learn = ctrl_config_overwrite_learn
        self.ctrl_config_overwrite_play = ctrl_config_overwrite_play

        # define sweep specific attributes
        self.relpath_config = str(relpath_config)
        self.project = project
        self.entity = entity
        self.series_name = series_name
        self.tags = tags
        self.hyperparameter_naming = hyperparameter_naming

        self.sweep_config = self._load_sweep_config(sweep_config)

    def update_config_overwrite(self, config: dict, key: str, value: Any) -> None:
        """
        This function updates the config overwrite dict for the learn and play function.

        Two special cases are handled:
        - "settings.agent.policy_kwargs.activation_fn": converts string to torch activation function.
        - "settings.agent.learning_rate": accepts a numeric constant or converts nested parameters with
            initial and final values to LinearSchedule. Nested parameters example:
                settings.agent.learning_rate:
                    parameters:
                    initial:
                        values: [0.0004, 0.0002, 0.0001]
                    final:
                        values: [0.0001, 0.00002, 0.00001]
        """
        # catch special cases
        if key == "settings.agent.policy_kwargs.activation_fn":
            if value == "ReLu":
                value = th.nn.ReLU
            elif value == "Tanh":
                value = th.nn.Tanh
            else:
                raise ValueError(f"Unsupported activation function: {value}")
        if key == "settings.agent.learning_rate" and isinstance(value, dict):
            if "initial" not in value or "final" not in value:
                raise ValueError("A scheduled learning_rate must be a dict with 'initial' and 'final' keys.")
            value = LinearSchedule(initial_p=value["initial"], final_p=value["final"]).value

        keys = key.split(".")
        d = config
        for k in keys[:-1]:
            if k not in d:
                d[k] = {}
            d = d[k]
        d[keys[-1]] = value

    def sanitize_value(self, v: Any) -> str:
        if isinstance(v, float):
            return f"{v:.4f}"
        s = str(v).replace(" ", "_").replace("[", "").replace("]", "").replace(",", "_")
        return re.sub(r"[^a-zA-Z0-9._-]", "_", s)

    def _load_sweep_config(self, cfg: str | dict[str, Any]) -> dict[str, Any]:
        if isinstance(cfg, dict):
            return cfg
        p = pathlib.Path(cfg)
        if not p.exists():
            raise FileNotFoundError(f"Sweep config file not found: {p}")
        if p.suffix in (".yaml", ".yml"):
            with pathlib.Path.open(p, "r") as f:
                return yaml.safe_load(f)
        if p.suffix == ".json":
            with pathlib.Path.open(p, "r") as f:
                return json.load(f)
        raise ValueError("Sweep config must be a YAML or JSON path or a dict")

    def _make_train_func(self, callbacks: Any = None) -> Callable:
        def train_func() -> None:
            trial_idx = getattr(self, "_trial_counter", 0)
            custom_series_name = f"{self.series_name}_{trial_idx:03d}"
            self._trial_counter = trial_idx + 1
            WANDB_ROOT.mkdir(parents=True, exist_ok=True)
            results_dir = self.root_path / "results" / custom_series_name

            run_name = "agent"
            _ = wandb.init(
                sync_tensorboard=True,
                name=f"{custom_series_name}/{run_name}",
                dir=str(WANDB_ROOT),
                save_code=False,
                reinit="finish_previous",
                tags=self.tags,
            )

            # Read hyperparameters from wandb config and inject into overwrite
            sweep_params = dict(wandb.config)
            for k, v in sweep_params.items():
                self.update_config_overwrite(self.ctrl_config_overwrite_learn, k, v)
                self.update_config_overwrite(self.ctrl_config_overwrite_play, k, v)

            # Create a descriptive trial name
            if self.hyperparameter_naming:
                run_name = "_".join([f"{k.split('.')[-1]}-{self.sanitize_value(v)}" for k, v in sweep_params.items()])
                # rename wandb run as now the hyperparameters are known
                wandb.run.name = f"{custom_series_name}/{run_name}"

            # Instantiate a eta ctrl and call learn/play with the trial overwrite
            experiment_learn = self.ctrl_class(
                root_path=self.root_path,
                config_name=self.ctrl_config_name,
                config_overwrite=self.ctrl_config_overwrite_learn,
                config_relpath=self.relpath_config,
            )

            experiment_learn.learn(series_name=custom_series_name, run_name=run_name, callbacks=callbacks)

            # overwrite number of envs for evaluation
            self.ctrl_config_overwrite_play["settings"]["n_environments"] = 1

            experiment_play = self.ctrl_class(
                root_path=self.root_path,
                config_name=self.ctrl_config_name,
                config_overwrite=self.ctrl_config_overwrite_play,
                config_relpath=self.relpath_config,
            )
            experiment_play.play(series_name=custom_series_name, run_name=run_name)

            # make sure we only have one eval env for clean logging
            assert experiment_play.config.settings.n_environments == 1

            wandb_summary = {}
            wandb_summary_path = results_dir / f"{run_name}_wandb_summary.json"
            try:
                with Path.open(wandb_summary_path, "r") as f:  # read json file
                    wandb_summary = json.load(f)
            except Exception:
                log.debug("Could not load wandb summary from path %s", wandb_summary_path, exc_info=True)

            self._log_wandb_summary(wandb_summary)

        return train_func

    def _log_wandb_summary(self, d: dict) -> dict[str, float]:
        flat: dict[str, float] = {}
        stack: list[tuple[str, dict]] = [("eval", d)]

        while stack:
            prefix, current = stack.pop()

            for k, v in current.items():
                key = f"{prefix}/{k}"

                # Case 1: {"value": <number>, "unit": "..."}
                if isinstance(v, dict):
                    if "value" in v and isinstance(v["value"], (int, float)):
                        flat[key] = float(v["value"])
                    else:
                        stack.append((key, v))

                # Case 2: direct numeric
                elif isinstance(v, (int, float)):
                    flat[key] = float(v)

        if flat and wandb.run is not None:
            wandb.run.summary.update(flat)

    def create_sweep(self) -> str:
        """Create the sweep only.

        :return: sweep_id of the created sweep.
        """
        self.sweep_id = wandb.sweep(self.sweep_config, project=self.project, entity=self.entity)

        return self.sweep_id

    def run_sweep(self, sweep_id: str | None = None, count: int | None = None, callbacks: Any = None) -> None:
        """
        Run the sweep. Call create_sweep() first to create the sweep and get a sweep id.

        :param sweep_id: sweep_id to run.
        :param count: Optional maximum number of agent runs to execute (passed to `wandb.agent`).
        """

        if sweep_id is None:
            raise RuntimeError("Sweep has not been created yet. Call create_sweep() first.")

        train_fn = self._make_train_func(callbacks=callbacks)
        wandb.agent(sweep_id, function=train_fn, count=count, project=self.project, entity=self.entity)

    def create_and_run_sweep(self, count: int | None = None, callbacks: Any = None):
        """
        Create and run the sweep.

        :param count: Optional maximum number of agent runs to execute (passed to `wandb.agent`).
        :return: sweep_id of the created sweep.
        """
        sweep_id = self.create_sweep()
        self.run_sweep(sweep_id=sweep_id, count=count, callbacks=callbacks)


class WandbSweepMasked(WandbSweep):
    ctrl_class = MaskableEtaCtrl
