"""Read-only join preflight and diagnostic slices; never instantiate a physical environment."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import ReplayDataset, require
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    CONSUMERS,
    ReplayObservationHistory,
    StartupContext,
    persistence_providers,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.contracts import DemandForecastRequest

WINDOW_START_S = 85800
WINDOW_END_S = 87000


def source_record(dataset: ReplayDataset, time_s: int) -> dict:
    require(type(time_s) is int and 0 <= time_s < 604800 and time_s % 60 == 0, "Unsupported diagnostic source time")
    index = time_s // 60
    mapping = dataset.source_mapping.iloc[index]
    instant = dataset.start + pd.Timedelta(seconds=time_s)
    return {
        "time_s": time_s,
        "source_timestamp_utc": mapping["source_timestamp_utc"],
        "source_local_timestamp_europe_berlin": mapping["source_local_timestamp_europe_berlin"],
        "fmu_hour_synthetic_utc": instant.hour + instant.minute / 60 + instant.second / 3600,
    } | dataset.minute_data.iloc[index].to_dict()


def boundary_preflight(dataset: ReplayDataset, context: StartupContext) -> dict:
    require(dataset.scenario == "S1" and dataset.variant == "ORIGINAL", "Boundary preflight requires S1 ORIGINAL")
    require(
        dataset.manifest["scenarios"]["S1"]["source_days_utc"][:2] == ["2025-02-11", "2025-09-08"],
        "Frozen first source-day transition changed",
    )
    history = ReplayObservationHistory(dataset, context)
    providers = persistence_providers(dataset, history)
    forecasts = []
    # Offline reveal assumptions for interface verification, not an executed FMU clock.
    for origin, duration, lead in ((82800, 3600, 3600), (86400, 900, 0), (87300, 900, 0)):
        history.reveal_completed(origin)
        for name, provider in providers.items():
            forecast = provider.predict(DemandForecastRequest(name, CONSUMERS[name], origin, duration, lead))
            require(forecast.information_cutoff_s == origin - 60, "Incorrect history across source-day join")
            forecasts.append(
                {
                    "agent": name,
                    "issued_at_s": origin,
                    "point_kw": forecast.point_kw,
                    "information_cutoff_s": forecast.information_cutoff_s,
                    "history_source_timestamp_utc": source_record(dataset, origin - 60)["source_timestamp_utc"],
                    "target_start_s": forecast.target_start_s,
                    "target_end_s": forecast.target_end_s,
                    "target_source_start_utc": dataset.source_mapping.iloc[int(forecast.target_start_s) // 60][
                        "source_timestamp_utc"
                    ],
                }
            )
    return {
        "evidence_kind": "offline input/history preflight; no physical FMU or market execution",
        "boundary_time_s": 86400,
        "diagnostic_window_s": [WINDOW_START_S, WINDOW_END_S],
        "last_original_minute": source_record(dataset, 86340),
        "first_next_day_minute": source_record(dataset, 86400),
        "forecasts": forecasts,
        "physical_state_continuity": "NOT EXECUTED; requires separate long-run approval",
        "scheduled_product_note": (
            "900/3600-s products align with midnight; outstanding lead-time products target the next synthetic day. "
            "Target coordinates are not forecast observations. No calendar reset or new target data."
        ),
    }


def save_boundary_diagnostics(
    directory: Path, dataset: ReplayDataset, report: dict, history: ReplayObservationHistory
) -> None:
    """Slice existing traces, retaining interval-start inputs separately from post-step states."""

    def window(frame: pd.DataFrame, clock: str) -> pd.DataFrame:
        if frame.empty:
            return frame
        return frame.loc[frame[clock].between(WINDOW_START_S, WINDOW_END_S)].copy()

    episode_path = directory / "smoke_000-01_episode.csv"
    if episode_path.exists():
        states = pd.read_csv(episode_path, sep=";", decimal=",")
        states.insert(0, "time_s", states.index * 180)
        window(states, "time_s").to_csv(directory / "boundary_states.csv", index=False)
    for field, filename, clock in (
        ("applied_inputs", "boundary_applied_inputs.csv", "time_s"),
        ("lifecycle", "boundary_lifecycle.csv", "time_s"),
        ("actions", "boundary_actions.csv", "time_s"),
        ("forecasts", "boundary_forecasts.csv", "forecast_issued_at_s"),
    ):
        frame = pd.DataFrame(report.get(field, []))
        if field == "actions" and not frame.empty:
            values = pd.DataFrame(frame.pop("values").to_list(), columns=report["action_names"])
            frame = frame.join(values)
        window(frame, clock).to_csv(directory / filename, index=False)
    reads = window(pd.DataFrame(history.reads), "as_of_s")
    if not reads.empty:
        reads["history_source_start_utc"] = [
            source_record(dataset, int(s))["source_timestamp_utc"] for s in reads.start_s
        ]
    reads.to_csv(directory / "boundary_history_access.csv", index=False)
    bidding = directory / "bidding_log.csv"
    if bidding.exists():
        trades = pd.read_csv(bidding)
        window(trades, "time").to_csv(directory / "boundary_market.csv", index=False)
