"""Read-only weekly diagnostics; unknown acceptance thresholds are never a PASS."""

from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis import (
    constraint_review,
    temperatures,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import METRIC_PATH


def quality_report(episode: pd.DataFrame, actions: pd.DataFrame, config: dict, market_log: pd.DataFrame) -> dict:
    frame = episode.copy()
    frame.index = np.arange(len(frame)) * 180
    stats = {
        name: {
            "initial": float(series.iloc[0]),
            "min": float(series.min()),
            "max": float(series.max()),
            "final": float(series.iloc[-1]),
            "unit": "degC",
        }
        for name, series in temperatures(frame).items()
    }
    review = constraint_review(SimpleNamespace(config=config, episode=frame, actions=actions))
    tracking = {}
    for agent in config["agents"]:
        if agent["type"] != "system_operator":
            continue
        base, params = agent["config"]["base_config"], agent["config"]["model_config"]["model_parameters"]
        inputs = base["env_inputs"]
        mean = (frame[inputs["fUpperTemperature"]] + frame[inputs["fLowerTemperature"]]) / 2
        target = np.where(
            frame[inputs["bProductionModeActivated"]] >= 0.5,
            params["target_temperature_production"],
            params["target_temperature_heating"],
        )
        error = mean - target
        tracking[agent["name"]] = {
            "sample_mae_K": float(abs(error).mean()),
            "sample_rmse_K": float(np.sqrt((error**2).mean())),
            "semantics": "SO mean-node target by production mode; descriptive, not a new KPI gate",
        }
    duration_h = max(len(frame) - 1, 0) * 180 / 3600
    switches = {
        name: {
            "transitions": int(series.diff().dropna().ne(0).sum()),
            "transitions_per_hour": float(series.diff().dropna().ne(0).sum() / duration_h) if duration_h else None,
        }
        for name, series in actions.items()
        if "bSetStatusOn" in name
    }
    modes = {
        name: {
            "on_s": int(frame[name].iloc[:-1].ge(0.5).sum() * 180),
            "semantics": "left-held sampled mode, terminal row excluded",
        }
        for name in ("bProductionModeActivated", "bHeatingModeActivated")
        if name in frame
    }
    profiles = {}
    for agent in config["agents"]:
        if agent["type"] != "consumer":
            continue
        base = agent["config"]["base_config"]
        signal = base["env_inputs"]["fHeatEnergy"]
        measurement = base.get("physical_measurements", {}).get(signal, {})
        if signal not in frame or measurement.get("kind") != "power" or measurement.get("unit") != "kW":
            continue
        series = frame[signal] * (1 if measurement["positive_direction"] == "injection" else -1)
        profiles[agent["name"]] = {
            "signal": signal,
            "unit": "kW",
            "sign": "positive injection; negative withdrawal",
            "min": float(series.min()),
            "max": float(series.max()),
            "injection_held_s": int(series.iloc[:-1].gt(0).sum() * 180),
            "withdrawal_held_s": int(series.iloc[:-1].lt(0).sum() * 180),
            "meaning": "Configured thermal profile, not a fabricated plant sensor or continuous interlock duration",
        }
    balancing = {}
    for network in ("HNHT", "HNLT"):
        rows = market_log.loc[(market_log.market_id == network) & (market_log.settlement_status == "completed")]
        balancing[network] = {
            "completed_intervals": len(rows),
            "positive_kwh": float(rows.settled_balancing_positive.sum()),
            "negative_kwh": float(rows.settled_balancing_negative.sum()),
            "meaning": "Existing signed cleared-minus-measured accounting; not unmet demand or a physical residual",
        }
    return {
        "operating_quality": "NOT ASSESSED",
        "classification": {
            "A": "Implemented model interlocks, not certified plant envelope",
            "B": "Controller target tracking",
            "C": "Preferred mean-node SOC bands",
            "D": "No approved network-performance acceptance thresholds",
        },
        "temperature_statistics": stats,
        "existing_constraint_review": review,
        "controller_tracking": tracking,
        "command_switching": switches,
        "modes": modes,
        "signed_consumer_profiles": profiles,
        "network_bound_exceedance_duration_s": None,
        "duration_status": "NOT ASSESSED: no approved network bounds or continuous-exceedance sampling convention",
        "market_balancing": balancing,
        "inventory": json.loads(METRIC_PATH.read_text(encoding="utf-8")),
        "inventory_revision_note": "Inventory v1 endpoint is historical; v2 terminal receipt governs finance",
        "initial_metric_note": "Exporter backfills derived initial metrics; raw initial states are saved separately",
    }
