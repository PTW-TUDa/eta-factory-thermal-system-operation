"""Native evaluate.py input discovery; no simulation or reconstruction of requests."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.visualization_adapter import (
    AUDIT_SERIES,
    BOILER_SERIES,
    FORECAST_SERIES,
    episode_views,
    forecast_view,
    market_views,
    ordered,
)
from eta_factory_thermal_system_operation.utils.visualization.comparison import metrics_from_evaluation
from eta_factory_thermal_system_operation.utils.visualization.contracts import (
    DataView,
    ForecastView,
    KPIView,
    RunContext,
)
from eta_factory_thermal_system_operation.utils.visualization.validation import episode_intervals

EPISODE_PATTERN = re.compile(r"(?P<run>.+)_(?P<episode>\d+-\d+)_episode\.csv$")
# Explicit coupled topology, not inferred from ledger column spelling or a current mutable config.
NATIVE_TOPOLOGY = {
    "BufferStorage_HNHT": ("system_operator", ("HNHT",)),
    "BufferStorage_HNLT": ("system_operator", ("HNLT",)),
    "CHP1System": ("converter", ("HNHT",)),
    "CHP2System": ("converter", ("HNHT",)),
    "CondensingBoilerSystem": ("converter", ("HNHT",)),
    "VSIStorageSystem": ("storage", ("HNHT",)),
    "StaticHeatingSystem": ("consumer", ("HNHT",)),
    "CentralMachineHeatingSystem": ("consumer", ("HNHT",)),
    "CentralMachineSupplySystem": ("consumer", ("HNLT",)),
    "CompressorSystem": ("consumer", ("HNLT",)),
    "UnderfloorHeatingSystem": ("consumer", ("HNLT",)),
    "InnerCapillaryTubeMatsSystem": ("consumer", ("HNLT",)),
    "HVFAStorageSystem": ("storage", ("HNLT",)),
    "OuterCapillaryTubeMatsSystem": ("converter", ("HNLT",)),
    "HeatPump1System": ("heat_pump", ("HNHT", "HNLT")),
    "HeatExchanger1System": ("heat_exchanger", ("HNHT", "HNLT")),
}


def discover_runs(root: Path, *, run_name=None) -> list[Path]:
    candidates = []
    for path in root.rglob("*_episode.csv"):
        if "plots" in path.relative_to(root).parts:
            continue
        match = EPISODE_PATTERN.fullmatch(path.name)
        if match and (run_name is None or run_name in {match["run"], path.stem}):
            candidates.append(path)
    return sorted(candidates)


def detect_input_mode(root: Path, *, input_mode="auto", run_name=None) -> str:
    if input_mode not in {"auto", "cohort", "single-run"}:
        raise ValueError("Input mode must be auto, cohort or single-run")
    if input_mode != "auto":
        return input_mode
    families = [root / name for name in (FORECAST_SERIES, AUDIT_SERIES, BOILER_SERIES)]
    if run_name is None and any(path.exists() for path in families):
        required = [families[0] / "manifest.json", families[1] / "provenance.json", families[2] / "manifest.json"]
        if not all(path.is_file() for path in required):
            raise ValueError("Incomplete historical cohort; explicitly select single-run only for native run artifacts")
        return "cohort"
    return "single-run"


def _start_timestamp(value) -> pd.Timestamp:
    if isinstance(value, str) and value.startswith("datetime.datetime("):
        node = ast.parse(value, mode="eval").body
        if (
            not isinstance(node, ast.Call)
            or not 3 <= len(node.args) <= 7
            or node.keywords
            or any(not isinstance(arg, ast.Constant) or type(arg.value) is not int for arg in node.args)
        ):
            raise ValueError("Unsupported serialized scenario start; no executable metadata is allowed")
        fields = dict(
            zip(
                ("year", "month", "day", "hour", "minute", "second", "microsecond"),
                [arg.value for arg in node.args],
                strict=False,
            )
        )
        value = pd.Timestamp(**fields)
    result = pd.Timestamp(value)
    if pd.isna(result):
        raise ValueError("Native run metadata must record scenario start")
    return result.tz_localize("UTC") if result.tzinfo is None else result.tz_convert("UTC")


def _agents_for_run(market, saved_config):
    if saved_config is not None:
        return saved_config["agents"], "saved run agent configuration"
    names = {column.removeprefix("buy_bid_") for column in market if column.startswith("buy_bid_")}
    unknown = names - set(NATIVE_TOPOLOGY)
    if unknown:
        raise ValueError(f"Unknown native trader topology; supply saved run agent config: {sorted(unknown)}")
    return [
        {
            "name": name,
            "type": NATIVE_TOPOLOGY[name][0],
            "config": {"base_config": {"connections_markets": list(NATIVE_TOPOLOGY[name][1])}},
        }
        for name in sorted(names)
    ], "explicit coupled adapter topology; original agent config was not saved"


def _market_forecasts(market, agents, context, offset):
    rows, providers = [], {}
    for agent in agents:
        if agent["type"] != "consumer":
            continue
        name = agent["name"]
        columns = {
            key: f"{key}_{name}"
            for key in (
                "forecast_point_kw",
                "forecast_provider_id",
                "forecast_information_cutoff_s",
                "forecast_target_start_s",
                "forecast_target_end_s",
            )
        }
        if not set(columns.values()) <= set(market):
            continue
        network = agent["config"]["base_config"]["connections_markets"][0]
        subset = market[(market.market_id == network) & (market.record_type == "clearing")]
        providers[name] = sorted(subset[columns["forecast_provider_id"]].dropna().unique())
        for row in subset.to_dict("records"):
            if pd.isna(row[columns["forecast_point_kw"]]):
                continue
            provider = row[columns["forecast_provider_id"]]
            if pd.isna(provider):
                continue
            cutoff = row[columns["forecast_information_cutoff_s"]]
            if not np.isfinite(cutoff):
                raise ValueError("Saved forecast point is missing its information cutoff")
            if provider in {"persistence", "ridge_regression"} and cutoff > row["scenario_time"]:
                raise ValueError("Causal forecast information cutoff is after issue time")
            rows.append(
                {
                    "agent": name,
                    "network": network,
                    "issued_at_s": row["scenario_time"],
                    "target_start_s": row[columns["forecast_target_start_s"]],
                    "target_end_s": row[columns["forecast_target_end_s"]],
                    "product_duration_s": row["product_type"],
                    "lead_time_s": row["lead_time"],
                    "predicted_raw_kw": row[columns["forecast_point_kw"]],
                    "actual_raw_kw": row.get(f"actual_target_kw_{name}", np.nan),
                    "provider": provider,
                    "information_cutoff_s": cutoff,
                }
            )
    return forecast_view(pd.DataFrame(rows), context, scenario_offset_s=offset) if rows else None, providers


@dataclass(frozen=True)
class SingleRunPlotData:
    context: RunContext
    run_directory: Path
    duration_s: float
    views: dict[str, DataView]
    sources: tuple[Path, ...]
    provenance: dict
    missing: dict[str, str]


def _run_context(info, directory, name, episode_id):
    settings = info["settings"]
    if settings.get("use_random_time_slice", False):
        raise ValueError("Random time slice lacks recorded actual start; configured scenario begin is not sufficient")
    dt, requested_duration = float(settings["sampling_time"]), float(settings["episode_duration"])
    if not np.isfinite(requested_duration) or requested_duration <= 0:
        raise ValueError("Native metadata requires positive finite episode duration")
    context = RunContext(
        directory.name,
        str(settings["scenario_time_begin"]),
        name,
        episode_id,
        "eta_heating_networks",
        _start_timestamp(settings["scenario_time_begin"]),
        dt,
        settings.get("seed"),
    )
    return context, requested_duration


def _load_kpis(reader, episode_path, context, duration):
    evaluation_path = episode_path.with_name(episode_path.stem + "_evaluation.json")
    if not evaluation_path.is_file():
        return None
    metrics = metrics_from_evaluation(
        reader.read(evaluation_path), context.variant, scope=f"{duration / 3600:g} h native run"
    )
    return KPIView(ordered(pd.DataFrame(metrics, columns=KPIView.required), KPIView), {}, (context,))


def _select_episode(root, run_name):
    candidates = discover_runs(root, run_name=run_name)
    if len(candidates) != 1:
        listing = "\n".join(str(path.relative_to(root)) for path in candidates)
        raise ValueError(
            f"Expected one native episode, found {len(candidates)}. Narrow --results-root or use --run-name.\n{listing}"
        )
    return candidates[0]


def load_single_run(reader, *, run_name=None):  # noqa: PLR0912 -- independent optional native artifacts
    episode_path = _select_episode(reader.root, run_name)
    match = EPISODE_PATTERN.fullmatch(episode_path.name)
    name, directory = match["run"], episode_path.parent
    info_path = directory / f"{name}_info.json"
    if not info_path.is_file():
        raise ValueError(
            f"Missing native run timing metadata: {info_path.name}; sampling/start cannot be guessed from hour"
        )
    info = reader.read(info_path)
    settings = info["settings"]
    context, requested_duration = _run_context(info, directory, name, match["episode"])
    dt = context.sampling_time_s
    episode = reader.read(episode_path, episode=True)
    duration = (len(episode) - 1) * dt
    if duration <= 0 or duration > requested_duration:
        raise ValueError("Native episode length exceeds configured duration or has no control intervals")
    episode_intervals(episode, dt, duration)
    has_temperatures = {"bProductionModeActivated", "bHeatingModeActivated"} <= set(episode)
    dispatch, powers, temperatures = episode_views(
        episode,
        context,
        duration_s=duration,
        include_temperatures=has_temperatures,
    )
    views = {"dispatch": dispatch, "powers": powers}
    if temperatures is not None:
        views["temperatures"] = temperatures
    missing = {
        "cross_provider_comparison": "Only one native run; no matched provider comparison cohort",
        "collapse": "Bid-to-action audit comparison evidence not available",
        "boiler_mechanism_comparison": "No paired C0/C1 experiment evidence",
        "transfer": "No saved REQUESTED trace/replay evidence; no requests are reconstructed",
    }
    if dispatch.frame.state.eq("unknown").all():
        missing["dispatch"] = "No recorded component status/loading evidence"
    if powers.frame[powers.frame.signal == "thermal"].value_kw.isna().all():
        missing["powers"] = "No native component heat-meter columns saved"
    if temperatures is not None and temperatures.frame[["upper_c", "middle_c", "lower_c"]].isna().all().all():
        missing["temperatures"] = "Network temperature levels not saved"
    market_path = directory / f"{name}_bidding_log.csv"
    providers, selected, settlement_counts, topology = {}, [], {}, None
    if market_path.is_file():
        market = reader.read(market_path)
        saved_config_path = directory / f"{name}_agents_config.json"
        saved_config = reader.read(saved_config_path) if saved_config_path.is_file() else None
        agents, topology = _agents_for_run(market, saved_config)
        offset = (market.scenario_time - market.time).dropna()
        if offset.empty or not np.isfinite(offset).all() or not np.allclose(offset, offset.iloc[0], rtol=0, atol=1e-9):
            raise ValueError("Invalid native market/forecast clock offset")
        forecast, providers = _market_forecasts(market, agents, context, offset.iloc[0])
        selected = [agent for agent, names in providers.items() if any(p != "legacy_scenario_window" for p in names)]
        views["clearing"], views["settlements"] = market_views(
            market,
            context,
            agents,
            selected,
            duration_s=duration,
            require_complete=False,
        )
        settlement_counts = market[market.settlement_start_s.notna()].groupby("market_id").size().to_dict()
        forecast_path = directory / f"{name}_forecast_records.csv"
        if forecast_path.is_file():
            forecast = forecast_view(reader.read(forecast_path), context, scenario_offset_s=offset.iloc[0])
        if forecast is not None:
            views["forecast"] = forecast
            complete = forecast.frame[["actual_kw", "prediction_kw"]].notna().all(axis=1)
            if complete.any():
                views["forecast_scores"] = ForecastView(
                    ordered(forecast.frame[complete], ForecastView), forecast.specs, forecast.contexts
                )
    else:
        missing["market"] = f"Native market log not saved: {market_path.name}"
    kpis = _load_kpis(reader, episode_path, context, duration)
    if kpis is not None:
        views["kpis"] = kpis
    else:
        missing["kpis"] = "Native evaluation JSON not saved"
    for capability, reason in (
        ("forecast", "Forecast point/clock metadata not saved"),
        ("forecast_scores", "No saved actual/prediction pairs; no truth reconstructed"),
        ("temperatures", "Required recorded temperature modes not saved"),
    ):
        if capability not in views:
            missing[capability] = reason
    provenance = {
        "native_info": info,
        "series_name": info.get("series", directory.name),
        "run_name": name,
        "episode_id": match["episode"],
        "selected_episode": str(episode_path.resolve()),
        "controller": info.get("setup", {}).get("agent_import"),
        "forecast_providers_by_agent": providers,
        "boiler_dispatch_mode": settings.get("agent", {}).get("boiler_dispatch_mode"),
        "start_utc": str(context.start_utc),
        "timezone_rule": "Naive native scenario timestamps use coupled UTC convention",
        "sampling_time_s": dt,
        "duration_s": duration,
        "requested_duration_s": requested_duration,
        "complete_episode": duration == requested_duration,
        "selected_consumers": selected,
        "consumer_selection_rule": "Saved non-legacy provider IDs; not proof of a cross-provider intervention",
        "topology_source": topology,
        "settlement_counts": settlement_counts,
        "expected_complete_settlement_periods": int(duration // 900),
        "forecast_truth_rule": "Saved post-hoc scenario-window means, possibly beyond simulated physical delivery",
        "forecast_scored_rows": len(views["forecast_scores"].frame) if "forecast_scores" in views else 0,
        "forecast_record_count": len(views["forecast"].frame) if "forecast" in views else 0,
    }
    return SingleRunPlotData(
        context, directory, duration, views, tuple(sorted(set(reader.sources))), provenance, missing
    )
