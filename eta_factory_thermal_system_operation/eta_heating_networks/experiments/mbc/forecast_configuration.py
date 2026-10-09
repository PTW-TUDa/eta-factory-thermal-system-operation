"""Experiment-only demand-provider selection; the canonical MBC config stays untouched."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pandas as pd

SELECTED_AGENTS = ("StaticHeatingSystem", "UnderfloorHeatingSystem", "InnerCapillaryTubeMatsSystem")
PROVIDERS = {
    "current": "legacy_scenario_window",
    "persistence": "persistence",
    "ridge": "ridge_regression",
    "oracle": "oracle_mean",
}


def provider_configuration(
    original: dict,
    provider: str,
    agents: tuple[str, ...],
    model_dir: Path | None,
    evaluation_start: str,
) -> dict:
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown forecast provider: {provider}")
    if not agents or len(set(agents)) != len(agents):
        raise ValueError("Select a non-empty, unique set of forecast consumers")
    configured = {agent["name"]: agent for agent in original["agents"]}
    for name in agents:
        if name not in configured or configured[name]["type"] != "consumer":
            raise ValueError(f"Forecast target must be a configured consumer: {name}")
    result = copy.deepcopy(original)
    if provider == "current":
        return result
    for agent in result["agents"]:
        if agent["name"] not in agents:
            continue
        params = agent["config"]["model_config"]["model_parameters"]
        params["forecast_provider"] = PROVIDERS[provider]
        if provider == "ridge":
            if model_dir is None:
                raise ValueError("ridge requires --ridge-model-dir")
            path = (model_dir / f"{agent['name']}.json").resolve()
            artifact = json.loads(path.read_text(encoding="utf-8"))
            cutoff = pd.Timestamp(artifact["training_cutoff_utc"])
            if cutoff > pd.Timestamp(evaluation_start, tz="UTC"):
                raise ValueError("Ridge training cutoff is later than evaluation start")
            if artifact["target_signal"] != params["demand_signal"]:
                raise ValueError("Ridge artifact target does not match consumer")
            params["forecast_model_artifact"] = str(path)
    return result
