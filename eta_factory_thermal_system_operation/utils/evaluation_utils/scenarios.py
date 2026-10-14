"""Reusable evaluation configuration, independent of controller and use case."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eta_factory_thermal_system_operation.utils.evaluation_utils.sampling import FmuParameters, StorageInitialization


@dataclass(frozen=True)
class EvaluationScenario:
    """Named simulation or live conditions translated to ETA Ctrl config overrides.

    Both initialization blocks live under ``settings.environment``. Omitting a
    block inherits the experiment settings. ETA Ctrl owns time selection through
    ``use_random_time_slice`` unless ``environment.episode_starts`` selects
    ``sequential`` windows, and seeds the environment through ``settings.seed``.
    """

    name: str
    source_path: Path
    root_path: Path
    settings: dict[str, Any]
    mode: str = "simulation"

    @classmethod
    def load(cls, name: str, directory: Path, root_path: Path) -> EvaluationScenario:
        """Load a named JSON file; validate all sampling options before play()."""
        if re.fullmatch(r"[a-z][a-z0-9_]*", name) is None:
            raise ValueError(f"Invalid evaluation scenario name: {name!r}.")
        path = directory / f"{name}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("name") != name or data.get("mode") not in ("simulation", "live"):
            raise ValueError("Scenario must have the requested name and simulation or live mode.")
        scenario = cls(name, path, root_path, data["settings"], mode=data["mode"])
        if scenario.mode == "live" and any(
            key in scenario.settings.get("environment", {}) for key in ("storage_initialization", "fmu_parameters")
        ):
            raise ValueError("Live scenarios cannot initialize simulated storage or FMU parameters.")
        scenario.config_overwrite()
        return scenario

    def config_overwrite(self) -> dict[str, Any]:
        """Translate declarative sampling blocks into environment constructor keys."""
        settings = deepcopy(self.settings)
        environment = settings.setdefault("environment", {})
        storage = environment.pop("storage_initialization", None)
        fmu = environment.pop("fmu_parameters", None)
        if storage is not None:
            environment["storage_initialization"] = StorageInitialization.from_dict(storage).resolved(self.root_path)
        if fmu is not None:
            environment["fmu_parameters"] = FmuParameters(**fmu).resolved(self.root_path)
        starts = environment.get("episode_starts")
        if starts is not None and starts.get("method") == "sequential":
            # Workers map to window indices, so the environment needs the effective worker count.
            environment["episode_starts"] = {**starts, "n_environments": settings.get("n_environments", 1)}
        return {"settings": settings}
