"""Approved pre-cutoff power observations and explicitly revealed replay history, not a training adapter."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as builder
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import ReplayDataset, require
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_evaluate import replay_agents
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.mbc_interface import (
    SCENARIO_SIGNALS,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.contracts import (
    DemandForecastRequest,
    ForecastUnavailableError,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.data_sources import HistoricalObservationRequest
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.providers import PersistenceForecastProvider

CONTEXT_PROTOCOL = Path(__file__).with_name("replay_startup_context.json")
START = pd.Timestamp("2025-01-07", tz="UTC")
CUTOFF = pd.Timestamp("2025-01-14", tz="UTC")
CONSUMERS = {f"{name}System": contract.scenario_id for name, contract in SCENARIO_SIGNALS.items()}


@dataclass
class StartupContext:
    powers: pd.DataFrame
    mapping: pd.DataFrame
    provenance: dict


def validate_history_frame(frame: pd.DataFrame, index: pd.Index) -> None:
    require(frame.index.equals(index), "Missing, duplicate, unordered or noncausal history timestamps")
    require(set(frame.columns) == set(CONSUMERS.values()), "Missing consumer history columns")
    require(np.isfinite(frame.to_numpy(dtype=float)).all(), "Missing/nonfinite consumer history; no zero imputation")


def load_startup_context(dataset: ReplayDataset) -> StartupContext:
    protocol = json.loads(CONTEXT_PROTOCOL.read_text(encoding="utf-8"))
    expected = {
        "schema_version": 1,
        "context_id": "REVISION-A-PERSISTENCE-STARTUP-v1",
        "source_sha256": dataset.manifest["source"]["sha256"],
        "start_utc": START.isoformat(),
        "end_exclusive_utc": CUTOFF.isoformat(),
        "fitting_cutoff_utc": CUTOFF.isoformat(),
        "cadence_s": 60,
        "unit": "kW",
        "sign_convention": "negative_for_consumption",
        "reveal_policy": (
            "minute at s available only after completion at s+60; advance only after a successful replay step"
        ),
        "role": (
            "runtime observation initialization only; no training, energy-ledger seeding, physical warmup "
            "or FMU-state initialization"
        ),
    }
    require(protocol == expected, "Unsupported startup context policy, units, signs or cutoff")
    source = HEATING_NETWORKS_ROOT.parent.parent / dataset.manifest["source"]["csv"]
    require(builder.sha256(source) == protocol["source_sha256"], "Startup source hash mismatch")
    columns = ["Time (UTC)", *CONSUMERS.values()]
    frame = pd.read_csv(source, sep=";", decimal=",", usecols=columns, float_precision="round_trip")
    stamps = pd.to_datetime(frame.pop("Time (UTC)"), format="%Y-%m-%d %H:%M:%S", utc=True)
    frame.index = pd.DatetimeIndex(stamps)
    frame = frame.loc[(frame.index >= START) & (frame.index < CUTOFF)].copy()
    expected_index = pd.date_range(START, CUTOFF, freq="min", inclusive="left")
    validate_history_frame(frame, expected_index)
    require(dataset.start.tz_localize("UTC") == CUTOFF, "Unexpected synthetic clock anchor")
    original_index = frame.index
    seconds = ((original_index - CUTOFF).total_seconds()).astype(int)
    mapping = pd.DataFrame(
        {
            "synthetic_time_s": seconds,
            "original_timestamp_utc": original_index.astype(str),
            "original_timestamp_berlin": original_index.tz_convert("Europe/Berlin").astype(str),
            "synthetic_timestamp_utc": (dataset.start.tz_localize("UTC") + pd.to_timedelta(seconds, unit="s")).astype(
                str
            ),
            "role": "pre_cutoff_runtime_context",
        }
    )
    frame.index = pd.Index(seconds, name="seconds")
    require(builder.sha256(source) == protocol["source_sha256"], "Startup source changed while loading")
    return StartupContext(
        frame,
        mapping,
        protocol
        | {"protocol_sha256": builder.sha256(CONTEXT_PROTOCOL), "samples": len(frame), "source_path": str(source)},
    )


class ReplayObservationHistory:
    """Causal channel: no automatic reveal from a forecast's claimed issuance time."""

    def __init__(self, dataset: ReplayDataset, context: StartupContext) -> None:
        validate_history_frame(context.powers, pd.Index(range(-604800, 0, 60), name="seconds"))
        self._history = context.powers.copy(deep=True)
        self._dataset = dataset
        self.context_provenance = context.provenance.copy()
        self.revealed_until_s = 0
        self.reads: list[dict] = []

    @property
    def time_origin(self) -> datetime:
        return self._dataset.start.to_pydatetime()

    def reveal_completed(self, elapsed_s: int) -> None:
        require(
            type(elapsed_s) is int and self.revealed_until_s <= elapsed_s <= 604800 and elapsed_s % 60 == 0,
            "Unsupported replay reveal boundary",
        )
        start = self.revealed_until_s
        if elapsed_s == start:
            return
        rows = self._dataset.minute_data.loc[:, list(CONSUMERS.values())].iloc[start // 60 : elapsed_s // 60].copy()
        require(
            rows.index.equals(
                pd.date_range(
                    self._dataset.start + pd.Timedelta(seconds=start), periods=(elapsed_s - start) // 60, freq="min"
                )
            ),
            "Missing, duplicate or shifted replay observation timestamps",
        )
        rows.index = pd.Index(range(start, elapsed_s, 60), name="seconds")
        validate_history_frame(rows, pd.Index(range(start, elapsed_s, 60), name="seconds"))
        self._history = pd.concat([self._history, rows])
        self.revealed_until_s = elapsed_s

    def historical_observations(self, request: HistoricalObservationRequest) -> pd.DataFrame:
        start, end, as_of = request.start_time_s, request.end_time_s, request.as_of_time_s
        require(
            request.signal_id in CONSUMERS.values()
            and start >= -604800
            and all(isfinite(t) and t % 60 == 0 for t in (start, end, as_of))
            and start < end <= as_of <= self.revealed_until_s,
            "Unsupported or unrevealed consumer history interval",
        )
        values = self._history.loc[(self._history.index >= start) & (self._history.index < end), request.signal_id]
        require(values.index.tolist() == list(range(int(start), int(end), 60)), "Missing completed observations")
        require(np.isfinite(values.to_numpy()).all(), "Nonfinite revealed observations")
        self.reads.append({"signal": request.signal_id, "start_s": start, "end_s": end, "as_of_s": as_of})
        return values.rename("value").to_frame().copy(deep=True)

    def known_future_exogenous(self, request) -> pd.DataFrame:
        raise ValueError("No known-future signals in the causal consumer-history channel")

    def oracle_target_values(self, request) -> pd.DataFrame:
        # Existing logging catches this exception and leaves post-hoc target diagnostics empty.
        raise ForecastUnavailableError("Oracle targets are not available through replay observation history")


def persistence_providers(dataset: ReplayDataset, history: ReplayObservationHistory) -> dict:
    config = replay_agents(dataset)
    agents = {a["name"]: a for a in config["agents"] if a["type"] == "consumer"}
    require(set(agents) == set(CONSUMERS), "Unexpected replay consumer dependencies")
    providers = {}
    for name, signal in CONSUMERS.items():
        cfg = agents[name]["config"]
        params = cfg["model_config"]["model_parameters"]
        contract = SCENARIO_SIGNALS[name.removesuffix("System")]
        require(
            params["demand_signal"] == signal
            and params["forecast_sign_convention"] == "negative_for_consumption"
            and params["forecast_source_cadence_s"] == 60
            and str(contract.unit) == "kW"
            and cfg["base_config"].get("physical_measurements", {}).get(contract.name)
            == {"kind": "power", "unit": "kW", "positive_direction": "injection"},
            "Unsupported consumer power/energy units, sign or history binding",
        )
        providers[name] = PersistenceForecastProvider(
            history, source_cadence_s=60, sign_convention="negative_for_consumption"
        )
    return providers


def bind_startup_history(controller, dataset: ReplayDataset, history: ReplayObservationHistory) -> None:
    """Simulation runner hook after normal agent setup and before the first control decision."""
    require(controller.time == 0 and history.revealed_until_s == 0, "History must bind before the first MAS bid")
    for name, provider in persistence_providers(dataset, history).items():
        consumer = controller.traders[name]
        require(consumer.type == "consumer" and consumer.demand_signal == CONSUMERS[name], "Consumer binding mismatch")
        consumer.forecast_data_source = history
        consumer.demand_forecast_provider = provider
        consumer.demand_forecast_provider_id = "persistence"
        consumer.has_demand = True
        consumer.agent_config["model_config"]["model_parameters"]["forecast_provider"] = "persistence"
    controller._forecast_source_origin = history.time_origin


def audit_startup(dataset: ReplayDataset, context: StartupContext) -> list[dict]:
    history = ReplayObservationHistory(dataset, context)
    records = []
    products = replay_agents(dataset)["environment_specific"]["products"]
    for name, provider in persistence_providers(dataset, history).items():
        for duration, leads in zip(*products, strict=True):
            for lead in leads:
                forecast = provider.predict(DemandForecastRequest(name, CONSUMERS[name], 0, duration, lead))
                require(forecast.information_cutoff_s == -60, "Incorrect startup forecast cutoff")
                records.append(
                    {
                        "agent": name,
                        "status": "AVAILABLE",
                        "provider": "persistence",
                        "point_kw": forecast.point_kw,
                        "product_duration_s": duration,
                        "lead_time_s": lead,
                        "history_window_s": [-60, 0],
                        "issued_at_s": 0,
                        "information_cutoff_s": forecast.information_cutoff_s,
                    }
                )
    return records
