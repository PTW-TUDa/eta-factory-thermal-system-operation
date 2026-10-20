"""Analyze a saved physical boundary run; no controller, environment or FMU execution."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BOUNDARY_S = 86400
WINDOW = (85800, 87000)
WIDE_WINDOW = (82800, 88200)
INPUT_SIGNALS = {
    "StaticHeatingSystem": "static_heating_thermal_load",
    "CentralMachineHeatingSystem": "hnht_central_machine_heating_thermal_load",
    "CentralMachineSupplySystem": "hnlt_central_machine_supply_thermal_load",
    "CompressorSystem": "compressor_thermal_load",
    "UnderfloorHeatingSystem": "underfloor_heating_thermal_load",
    "InnerCapillaryTubeMatsSystem": "inner_capillary_tube_mats_thermal_load",
}
TRACE_FILES = {
    "inputs": "applied_inputs.csv",
    "lifecycle": "lifecycle.csv",
    "history": "history_access.csv",
    "market": "bidding_log.csv",
    "boiler": "boiler_dispatch.csv",
}
BOUNDARY_FILES = [
    f"boundary_{name}.csv"
    for name in ("states", "applied_inputs", "lifecycle", "actions", "forecasts", "history_access", "market")
]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def window(frame: pd.DataFrame, bounds: tuple[int, int] = WINDOW) -> pd.DataFrame:
    """Select existing elapsed-second samples only, without interpolation."""
    return frame.loc[frame.index.to_series().between(*bounds)].copy()


@dataclass
class SavedRun:
    directory: Path
    report: dict
    episode: pd.DataFrame
    traces: dict[str, pd.DataFrame]
    actions: pd.DataFrame
    forecasts: pd.DataFrame
    config: dict


def load_saved_run(directory: Path) -> SavedRun:
    directory = directory.resolve()
    required = [
        "physical_smoke.json",
        "preflight.json",
        "smoke_000-01_episode.csv",
        "effective_agents_config.json",
        "startup_context_kw.csv",
        "startup_context_mapping.csv",
        *TRACE_FILES.values(),
        *BOUNDARY_FILES,
    ]
    missing = [name for name in required if not (directory / name).is_file()]
    require(not missing, f"Missing required saved artifacts: {missing}")
    report = json.loads((directory / "physical_smoke.json").read_text(encoding="utf-8"))
    preflight = json.loads((directory / "preflight.json").read_text(encoding="utf-8"))
    require(
        all(
            preflight.get(key) == report.get(key)
            for key in ("scenario", "variant", "requested_duration_s", "data_sha256", "fmu_sha256")
        ),
        "Saved preflight and physical result identities differ",
    )
    require(
        report.get("status") == "PASS"
        and report.get("simulation_executed") is True
        and report.get("fmu_instantiated") is True
        and report.get("dry_run") is False
        and report.get("scenario") == "S1"
        and report.get("variant") == "ORIGINAL"
        and report.get("validation_kind") == "first_day_boundary",
        "Requires a successful saved S1 ORIGINAL physical boundary execution, not dry/stub/partial evidence",
    )
    require(
        report.get("requested_duration_s") == report.get("simulated_duration_s") == 88200
        and report.get("sampling_time_s") == 180
        and report.get("completed_controller_steps") == 490
        and report.get("environment_reset_calls") == report.get("simulator_initialization_calls") == 1,
        "Invalid saved physical duration, step budget or lifecycle",
    )
    traces = {name: pd.read_csv(directory / filename) for name, filename in TRACE_FILES.items()}
    lifecycle = traces["lifecycle"]
    require(
        lifecycle.time_s.tolist() == list(range(0, 88201, 180))
        and lifecycle.n_steps.tolist() == list(range(491))
        and lifecycle.simulator_identity.eq(lifecycle.simulator_identity.iloc[0]).all(),
        "Missing/duplicate elapsed timestamps or discontinuous simulator lifecycle",
    )
    episode = pd.read_csv(directory / "smoke_000-01_episode.csv", sep=";", decimal=",", index_col=0)
    require(episode.index.tolist() == list(range(491)), "Incomplete or reordered physical episode states")
    episode.index = pd.Index(lifecycle.time_s, name="time_s")
    require(np.isfinite(episode.to_numpy(dtype=float)).all(), "Nonfinite saved episode values")
    actions = pd.DataFrame([row["values"] for row in report["actions"]], columns=report["action_names"])
    actions.index = pd.Index([row["time_s"] for row in report["actions"]], name="time_s")
    require(actions.index.tolist() == list(range(0, 88200, 180)), "Missing/duplicate physical decisions")
    require(traces["inputs"].time_s.tolist() == actions.index.tolist(), "Applied-input timeline differs from decisions")
    config = json.loads((directory / "effective_agents_config.json").read_text(encoding="utf-8"))
    return SavedRun(directory, report, episode, traces, actions, pd.DataFrame(report["forecasts"]), config)


def temperatures(episode: pd.DataFrame) -> pd.DataFrame:
    columns = [c for c in episode if "temperature" in c.lower() and c != "absolute_temperature_error"]
    result = episode[columns].copy()
    for column in columns:
        if column.endswith("_K"):
            result[column] -= 273.15
    return result


def temperature_statistics(episode: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for signal, values in temperatures(episode).items():
        short_delta = window(values).diff().dropna()
        wide_delta = window(values, WIDE_WINDOW).diff().dropna()
        rows.append(
            {
                "signal": signal,
                "unit": "degC",
                "initial": values.iloc[0],
                "min": values.min(),
                "max": values.max(),
                "final": values.iloc[-1],
                "at_86220_s": values.loc[86220],
                "at_86400_s": values.loc[86400],
                "at_86580_s": values.loc[86580],
                "first_post_join_delta_K": values.loc[86580] - values.loc[86400],
                "max_short_abs_delta_K_per_180s": short_delta.abs().max(),
                "max_short_delta_end_s": int(short_delta.abs().idxmax()),
                "max_wide_abs_delta_K_per_180s": wide_delta.abs().max(),
                "max_startup_abs_delta_K_per_180s": values.loc[:1800].diff().abs().max(),
            }
        )
    return pd.DataFrame(rows)


def provenance_and_causality(run: SavedRun) -> dict:
    # Load archived data and the approved prefix only, never the physical smoke runtime.
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (  # noqa: PLC0415
        load_replay_dataset,
    )
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (  # noqa: PLC0415
        load_startup_context,
    )

    dataset = load_replay_dataset("S1", "ORIGINAL")
    r, applied, forecasts = run.report, run.traces["inputs"], run.forecasts
    require(sha256(dataset.path) == r["data_sha256"], "Saved scenario hash differs from validated ORIGINAL")
    require(sha256(dataset.directory / "provenance.json") == r["bundle_provenance_sha256"], "Provenance hash mismatch")
    require(sha256(ROOT / "environment/eta_heating_networks.fmu") == r["fmu_sha256"], "FMU hash mismatch")
    source = ROOT.parent.parent / dataset.manifest["source"]["csv"]
    require(sha256(source) == r["startup_context"]["source_sha256"], "Original source hash mismatch")
    indexes = applied.time_s.to_numpy(dtype=int) // 60
    columns = list(dataset.minute_data.columns)
    require(
        np.allclose(applied[columns], dataset.minute_data.iloc[indexes][columns], rtol=0, atol=1e-12),
        "Recorded archived inputs differ from frozen source values",
    )
    require(
        applied.source_timestamp_utc.tolist() == dataset.source_mapping.iloc[indexes].source_timestamp_utc.tolist(),
        "Source timestamp mapping mismatch",
    )
    require(set(forecasts.agent) == set(INPUT_SIGNALS), "Incomplete six-consumer forecast evidence")
    require(
        forecasts.forecast_provider_id.eq("persistence").all()
        and forecasts.forecast_status.eq("ok").all()
        and forecasts.forecast_fallback_from.fillna("").eq("").all(),
        "Noncausal provider or fallback present",
    )
    require(
        forecasts.forecast_information_cutoff_s.eq(forecasts.forecast_issued_at_s - 60).all(),
        "Forecast information cutoff violates completed-minute policy",
    )
    prefix = pd.read_csv(run.directory / "startup_context_kw.csv", index_col=0)
    approved = load_startup_context(dataset)
    require(
        prefix.index.equals(approved.powers.index)
        and prefix.columns.equals(approved.powers.columns)
        and np.allclose(prefix, approved.powers, rtol=0, atol=1e-12),
        "Saved startup powers differ from approved original observations",
    )
    require(
        approved.provenance["protocol_sha256"] == r["startup_context"]["protocol_sha256"],
        "Saved startup policy differs from approved protocol",
    )
    for row in forecasts.itertuples():
        cutoff = int(row.forecast_information_cutoff_s)
        signal = INPUT_SIGNALS[row.agent]
        expected = prefix.loc[cutoff, signal] if cutoff < 0 else dataset.minute_data.iloc[cutoff // 60][signal]
        require(abs(row.forecast_point_kw - expected) <= 1e-10, "Forecast differs from last completed signed kW")
        duration = row.forecast_target_end_s - row.forecast_target_start_s
        lead = row.forecast_target_start_s - row.forecast_issued_at_s
        require(
            (duration == 900 and lead == 0) or (duration == 3600 and lead in (0, 3600, 7200)),
            "Unsupported synthetic forecast product identity",
        )
    history = run.traces["history"]
    require(set(history.signal) == set(INPUT_SIGNALS.values()), "Missing/unexpected consumer history signals")
    require(
        (history.start_s == history.as_of_s - 60).all()
        and history.end_s.eq(history.as_of_s).all()
        and history.as_of_s.isin(run.actions.index).all(),
        "History reads exceed completed decision boundary",
    )
    return {
        "status": "VERIFIED",
        "source_sha256": sha256(source),
        "data_sha256": r["data_sha256"],
        "fmu_sha256": r["fmu_sha256"],
        "forecast_records": len(forecasts),
        "history_reads": len(history),
        "agents": sorted(INPUT_SIGNALS),
        "max_history_as_of_s": float(history.as_of_s.max()),
        "scope": "Saved demand forecast/history traces and preserved implementation; not all exogenous prices",
    }


def constraint_review(run: SavedRun) -> dict:
    rows = []
    for agent in run.config["agents"]:
        parameters = agent["config"].get("model_config", {}).get("model_parameters", {})
        if "temperature_limits" not in parameters:
            continue
        inputs = agent["config"]["base_config"]["env_inputs"]
        low, high = parameters["temperature_limits"]
        upper, lower = run.episode[inputs["fUpperTemperature"]], run.episode[inputs["fLowerTemperature"]]
        mean = (upper + lower) / 2
        rows.append(
            {
                "agent": agent["name"],
                "category": "model SOC band, not hard safety",
                "unit": "degC",
                "lower": low,
                "upper": high,
                "mean_min": float(mean.min()),
                "mean_max": float(mean.max()),
                "mean_outside_samples": int(((mean < low) | (mean > high)).sum()),
                "upper_node_above_band_samples": int((upper > high).sum()),
                "target_parameters": {k: v for k, v in parameters.items() if k.startswith("target_temperature")},
            }
        )
    state_config = pd.read_csv(ROOT / "experiments/mbc/state_variables.csv", sep=";")
    bounds = state_config.set_index("name").loc[run.actions.columns]
    values = run.actions.to_numpy()
    action_ok = (
        np.isfinite(values).all()
        and (values >= bounds.low_value.to_numpy()).all()
        and (values <= bounds.high_value.to_numpy()).all()
    )
    require(action_ok, "Saved actions violate configured actuator bounds")
    abort_count = int(state_config[["abort_condition_min", "abort_condition_max"]].notna().any(axis=1).sum())
    hp = []
    for sensor in ("T1", "T2"):
        key = f"diagnostic_HP_internal_conditionCheck_{sensor}"
        e = run.episode
        bad = (e[key] < e[f"{key}_min"]) | (e[key] > e[f"{key}_max"])
        hp.append(
            {
                "sensor": key,
                "unit": "K",
                "min": float(e[key].min()),
                "max": float(e[key].max()),
                "limit_min": float(e[f"{key}_min"].iloc[0]),
                "limit_max": float(e[f"{key}_max"].iloc[0]),
                "outside_samples": int(bad.sum()),
                "outside_times_s": e.index[bad].tolist(),
                "physical_on_during_outside": e.loc[bad, "diagnostic_HP_internal_physical_bStatusOn"].tolist(),
                "recorded_interlock_response": e.loc[
                    bad,
                    [
                        c
                        for c in (
                            "diagnostic_HP_internal_conditionCheck_fSetPointInternal",
                            "diagnostic_HP_internal_physical_fOperatingPoint",
                            "HNHT_HNLT_HeatPump1System_P_el",
                        )
                        if c in e
                    ],
                ]
                .reset_index()
                .to_dict("records"),
            }
        )
    return {
        "model_temperature_bands": rows,
        "action_bounds": "VERIFIED",
        "declared_abort_bounds": abort_count,
        "hp_component_interlocks": hp,
        "operating_quality_compliance": "UNDETERMINED",
        "safety_note": "Model bands, setpoints and observation-space ranges are not hard network safety limits",
    }


def market_review(run: SavedRun) -> dict:
    market = run.traces["market"]
    require(set(market.market_id) == {"HNHT", "HNLT"}, "Missing network-specific market evidence")
    difference = (market.total_cleared_buy_qty - market.total_cleared_sell_qty).abs().max()
    settlements = market.loc[market.settlement_status.isin(["completed", "reconstructed_no_price"])]
    require(not settlements.duplicated(["market_id", "settlement_end_s"]).any(), "Duplicate settlement intervals")
    return {
        "cleared_buy_sell_max_difference_kwh": float(difference),
        "record_counts": market.groupby(["market_id", "record_type"])
        .size()
        .rename("rows")
        .reset_index()
        .to_dict("records"),
        "last_settlement_end_s": float(settlements.settlement_end_s.max()),
        "terminal_policy": "reconstructed_no_price on copies; no post-terminal control action",
        "boundary_records": market.loc[
            market.time.isin([82800, 86400, 87300, 88200]),
            ["time", "market_id", "product_type", "lead_time", "total_cleared_qty", "settlement_status"],
        ].to_dict("records"),
        "caveat": "Clearing energy is per product [kWh], not additive physical energy across overlapping horizons; "
        "no future full-week settlement or overall causal-price claim",
    }


def week_readiness() -> dict:
    return {
        "verdict": "BLOCKED",
        "expected_duration_s": 604800,
        "expected_steps": 3360,
        "expected_states": 3361,
        "last_control_tick_s": 604620,
        "verified_static": [
            "Replay manager has 3360 real 180-s ticks plus observation-only terminal hold",
            "History reveals up to 604800, all six consumers; no original-neighbor lookup",
            "900/3600-s products retain synthetic coordinates; raw stepping avoids VecEnv reset",
        ],
        "remaining": [
            "Dedicated approved full-week executor: current smoke budget is only 1800/88200 s",
            "Promote explicit causal hook without silently changing preparation-only B0 contract",
            "Approve/test terminal product policy for forecasts, bids, prices and commitments",
            "Review HNLT excursions, applicable operating criteria and HP interlock activations",
            "Separate approval for full-week physical execution",
        ],
        "tail_example": {
            "last_hourly_issuance_s": 601200,
            "lead_s": 7200,
            "target_start_s": 608400,
            "target_end_s": 612000,
        },
        "first_unsupported_price_product": {
            "issuance_s": 597600,
            "duration_s": 3600,
            "lead_s": 7200,
            "target_start_s": 604800,
            "target_end_s": 608400,
        },
        "price_boundary": "INFERRED from unmodified ConverterAgent: empty DynamicObject future price window "
        "raises ValueError, even if the causal demand provider can forecast that target",
        "policy_note": "Persistence can produce an unobserved constant target beyond the horizon, but that does "
        "not authorize future measurements, price extrapolation or out-of-horizon settlement",
        "not_verified": "Seven-day physical behavior, peak process memory, remaining joins and full-week settlements",
    }


def analyze(directory: Path) -> Path:
    run = load_saved_run(directory)
    provenance = provenance_and_causality(run)
    stats = temperature_statistics(run.episode)
    constraints, market = constraint_review(run), market_review(run)
    original_files = {p.name: sha256(p) for p in run.directory.iterdir() if p.is_file()}
    summary = {
        "evidence": "VERIFIED saved physical traces, no analysis-time FMU execution",
        "run": str(run.directory),
        "runtime": {
            key: run.report[key]
            for key in (
                "requested_duration_s",
                "simulated_duration_s",
                "sampling_time_s",
                "completed_controller_steps",
                "environment_reset_calls",
                "simulator_initialization_calls",
                "history_revealed_until_s",
                "first_valid_forecast_and_bid_time_s",
                "termination_reason",
                "python_warnings",
            )
        },
        "logged_states": len(run.episode),
        "algorithm_activation_samples": {
            c: run.episode[c].value_counts().to_dict()
            for c in run.episode
            if c.endswith("control_bAlgorithmModeActivated")
        },
        "provenance": provenance,
        "constraints": constraints,
        "market": market,
        "week_readiness": week_readiness(),
        "internal_wall_s": run.report["wall_clock_s"],
        "existing_artifact_bytes": sum(p.stat().st_size for p in run.directory.iterdir() if p.is_file()),
        "loaded_dataframe_bytes": int(
            sum(
                f.memory_usage(deep=True).sum() for f in [run.episode, run.actions, run.forecasts, *run.traces.values()]
            )
        ),
        "memory_note": "Loaded analysis frames only; original simulator process RSS was not measured",
        "original_artifact_sha256": original_files,
    }
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    output = run.directory / f"analysis_{stamp}_{uuid4().hex[:8]}"
    output.mkdir(exist_ok=False)
    stats.to_csv(output / "temperature_statistics.csv", index=False)
    window(run.episode, WIDE_WINDOW).to_csv(output / "physical_wide_window.csv")
    run.traces["inputs"].set_index("time_s").loc[[86220, 86400]].to_csv(output / "applied_join_inputs.csv")
    run.forecasts.loc[run.forecasts.forecast_issued_at_s.isin([82800, 86400, 87300])].to_csv(
        output / "join_forecasts.csv", index=False
    )
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis_plots import (  # noqa: PLC0415
        save_plots,
    )

    save_plots(run, output)
    require(
        all(sha256(run.directory / name) == digest for name, digest in original_files.items()),
        "Original saved artifacts changed during analysis",
    )
    with (output / "analysis.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2, allow_nan=False)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    output = analyze(args.run_dir)
    print(f"Existing-run analysis saved: {output}\n168-hour Persistence readiness: BLOCKED (see analysis.json)")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
