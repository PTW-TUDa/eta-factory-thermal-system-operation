"""Prespecified live=False C0/C1 Boiler mechanism test; no market or KPI changes."""

from __future__ import annotations

import argparse
import json
import subprocess
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_comparison import (
    REPO_ROOT,
    aggregate_variant,
    evaluation_command,
    execute_variant,
    save_json,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_configuration import (
    SELECTED_AGENTS,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_metrics import baseline_gate
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_training import sha256
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.boiler_dispatch import (
    BOILER_OBSERVATIONS,
    BOILER_RETURN_K,
    BOILER_VOLUME_FLOW_M3_S,
    boiler_temperature,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import (
    HEATING_NETWORKS_ROOT,
    MBC_AGENTS_CONFIG_PATH,
)

REFERENCE_SERIES = "EXP-2026-10-09-coupled-forecast-v3"
VARIANTS = {"F1": "persistence", "F2": "ridge", "F3": "oracle"}
PREFIX = "HNHT_CondensingBoilerSystem"
POWER = f"{PREFIX}_WMZ331_sensorState_fHeatFlowRate"
SETPOINT = f"{PREFIX}_setSetPoint_fSetPointAlgorithm"
TOLERANCE = 1e-9


def controller_observed_interval_energy(power_kw: np.ndarray) -> np.ndarray:
    """Match Box(float32) observations; terminal reconstruction reads the final CSV row directly."""
    values = np.asarray(power_kw, dtype=float)
    if values.shape != (480,):
        raise ValueError("Expected 480 endpoint power samples")
    observed = values.astype(np.float32).astype(float)
    observed[-1] = values[-1]
    return observed.reshape(96, 5).sum(axis=1) * 180 / 3600


def diagnostic_gate(reference: Path, current: Path) -> dict:
    """Allow only the explicitly added readbacks, never omissions or other new columns."""
    differences = {}
    for suffix, kwargs in (("000-01_episode.csv", {"sep": ";", "decimal": ","}), ("bidding_log.csv", {})):
        left = pd.read_csv(reference / f"baseline_{suffix}", **kwargs)
        right = pd.read_csv(current / f"baseline_{suffix}", **kwargs)
        expected = set(BOILER_OBSERVATIONS) if suffix == "000-01_episode.csv" else set()
        if set(right) - set(left) != expected or set(left) - set(right):
            raise RuntimeError(f"C0 diagnostic gate: unexpected columns in {suffix}")
        try:
            pd.testing.assert_frame_equal(left, right[list(left)], check_exact=False, rtol=0, atol=1e-12)
        except AssertionError as exc:
            raise RuntimeError(f"C0 diagnostic gate failed: {suffix}") from exc
        numeric = left.select_dtypes(include="number").columns
        differences[suffix] = float((left[numeric] - right[numeric]).abs().max().max())
    left = json.loads((reference / "baseline_000-01_episode_evaluation.json").read_text())
    right = json.loads((current / "baseline_000-01_episode_evaluation.json").read_text())
    if left != right:
        raise RuntimeError("C0 diagnostic gate: official evaluation differs")
    return {"passed": True, "maximum_differences": differences, "extra_readbacks": sorted(BOILER_OBSERVATIONS)}


def boiler_trace(directory: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    # Round-trip parsing preserves the exact serialized float32 action readbacks.
    episode = pd.read_csv(directory / "baseline_000-01_episode.csv", sep=";", decimal=",", float_precision="round_trip")
    dispatch = pd.read_csv(directory / "baseline_boiler_dispatch.csv", float_precision="round_trip")
    if len(dispatch) != 480 or not np.array_equal(dispatch.time_s, np.arange(480) * 180):
        raise RuntimeError("Expected 480 time-aligned Boiler command records")
    after = episode.iloc[1:].reset_index(drop=True)
    dispatch["period"] = (dispatch.time_s / 900).astype(int)
    dispatch["written_setpoint_c"] = after[SETPOINT]
    dispatch["selected_setpoint_c"] = after.diagnostic_CB_selected_setpoint_C
    dispatch["nested_selected_setpoint_c"] = after.diagnostic_CB_nested_selected_setpoint_C
    dispatch["written_on"] = after[f"{PREFIX}_control_bSetStatusOnAlgorithm"]
    dispatch["selected_on"] = after.diagnostic_CB_selected_on
    dispatch["physical_on"] = after.diagnostic_CB_physical_on
    dispatch["physical_heat_kw"] = after[POWER]
    dispatch["physical_energy_kwh"] = after[POWER] * 180 / 3600
    dispatch["gas_energy_kwh"] = after[f"{PREFIX}_P_gas"] * 180 / 3600
    # RuleBased writes through Box(float32); compare readbacks with the actually written value.
    if not np.allclose(dispatch.written_setpoint_c, dispatch.mapped_temperature_c.astype(np.float32), atol=0, rtol=0):
        raise RuntimeError("Mapped Boiler temperature differs from the recorded float32 action")
    if not np.allclose(dispatch.selected_setpoint_c, dispatch.written_setpoint_c, atol=TOLERANCE, rtol=0):
        raise RuntimeError("FMU did not select the written Boiler temperature")
    if not np.allclose(dispatch.nested_selected_setpoint_c, dispatch.written_setpoint_c, atol=TOLERANCE, rtol=0):
        raise RuntimeError("Nested Boiler did not receive the selected system temperature")
    if not np.array_equal(dispatch.selected_on, dispatch.written_on):
        raise RuntimeError("FMU did not select the written Boiler ON command")
    periods = dispatch.groupby("period").agg(
        allocated_sell_kwh=("allocated_sell_kwh", "first"),
        allocated_buy_kwh=("allocated_buy_kwh", "first"),
        requested_power_kw=("requested_power_kw", "first"),
        written_setpoint_c=("written_setpoint_c", "mean"),
        delivered_kwh=("physical_energy_kwh", "sum"),
        gas_kwh=("gas_energy_kwh", "sum"),
    )
    for column in ("allocated_sell_kwh", "allocated_buy_kwh", "requested_power_kw"):
        grouped = dispatch.groupby("period")[column]
        if (grouped.max() != grouped.min()).any() or dispatch[column].isna().any():
            raise RuntimeError(f"Unexpected intra-product change in {column}")
    periods["requested_energy_kwh"] = (periods.allocated_sell_kwh - periods.allocated_buy_kwh).abs()
    if not np.allclose(periods.requested_energy_kwh * 4, periods.requested_power_kw, atol=TOLERANCE, rtol=0):
        raise RuntimeError("Power request is inconsistent with the 900 s market allocation")
    periods["delivery_error_kwh"] = periods.delivered_kwh - periods.requested_energy_kwh
    periods["absolute_error_kwh"] = periods.delivery_error_kwh.abs()
    periods["relative_error"] = periods.delivery_error_kwh / periods.requested_energy_kwh.where(
        periods.requested_energy_kwh > TOLERANCE
    )
    bidding = pd.read_csv(directory / "baseline_bidding_log.csv")
    settled = bidding[(bidding.market_id == "HNHT") & bidding.settlement_start_s.notna()]
    measured = (
        settled["settled_real_energy_pos_CondensingBoilerSystem"].to_numpy()
        - settled["settled_real_energy_neg_CondensingBoilerSystem"].to_numpy()
    )
    observed_energy = controller_observed_interval_energy(dispatch.physical_heat_kw.to_numpy())
    if len(measured) != 96 or not np.allclose(measured, observed_energy, atol=TOLERANCE, rtol=0):
        raise RuntimeError("Post-hoc Boiler integration disagrees with existing settlement accounting")
    periods["settled_real_energy_kwh"] = measured
    periods["physical_vs_settled_precision_difference_kwh"] = periods.delivered_kwh - measured
    active = dispatch.written_on > 0.5
    summary = {
        "allocated_sell_kwh": float(periods.allocated_sell_kwh.sum()),
        "allocated_buy_kwh": float(periods.allocated_buy_kwh.sum()),
        "requested_energy_kwh": float(periods.requested_energy_kwh.sum()),
        "mean_requested_power_kw": float(dispatch.requested_power_kw.mean()),
        "delivered_energy_kwh": float(periods.delivered_kwh.sum()),
        "runtime_h_physical_nested": float((dispatch.physical_on > 0.1).sum() * 180 / 3600),
        "gas_kwh": float(periods.gas_kwh.sum()),
        "sum_absolute_interval_delivery_error_kwh": float(periods.absolute_error_kwh.sum()),
        "signed_delivery_error_kwh": float(periods.delivery_error_kwh.sum()),
        "relative_errors_exclude_zero_requests": True,
        "maximum_controller_integration_vs_settlement_kwh": float(np.max(np.abs(observed_energy - measured))),
        "maximum_episode_vs_settlement_precision_difference_kwh": float(
            np.max(np.abs(periods.delivered_kwh.to_numpy() - measured))
        ),
        "command_count": len(dispatch),
        "active_count": int(active.sum()),
        "status_counts_all_steps": dispatch.status.value_counts().astype(int).to_dict(),
        "status_counts_active_steps": dispatch.loc[active, "status"].value_counts().astype(int).to_dict(),
    }
    dispatch.to_csv(directory / "boiler_trace.csv", index=False)
    periods.to_csv(directory / "boiler_periods.csv")
    return dispatch, periods, summary


def comparison_trace(left: pd.DataFrame, right: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Count paired associations; shared-market feedback prevents exclusive causal attribution."""
    if not np.array_equal(left.time_s, right.time_s):
        raise ValueError("Compared Boiler traces have different time origins")
    result = pd.DataFrame({"time_s": left.time_s, "period": left.period})
    columns = {
        "allocation": "allocated_sell_kwh",
        "power_request": "requested_power_kw",
        "written_setpoint": "written_setpoint_c",
        "selected_setpoint": "selected_setpoint_c",
        "physical_response": "physical_heat_kw",
    }
    for label, column in columns.items():
        result[f"left_{label}"] = left[column]
        result[f"right_{label}"] = right[column]
        result[f"different_{label}"] = (left[column] - right[column]).abs() > TOLERANCE
    result["chain"] = result[[f"different_{label}" for label in columns]].all(axis=1)
    result["same_allocation"] = ~result.different_allocation
    for status in ("lower_bound_clipped", "upper_bound_clipped", "fallback"):
        result[f"same_action_{status}"] = (
            result.different_power_request
            & ~result.different_written_setpoint
            & left.status.eq(status)
            & right.status.eq(status)
        )
    # A fixed-observation counterfactual tests mapping sensitivity separately from trajectory feedback.
    counterfactual = []
    for lrow, rrow in zip(left.itertuples(), right.itertuples(), strict=True):
        obs = {
            BOILER_RETURN_K: lrow.return_temperature_c + 273.15,
            BOILER_VOLUME_FLOW_M3_S: lrow.volume_flow_m3_h / 3600,
        }
        baseline = 59.0  # The prespecified 2024-11-01 window is entirely building/heating mode.
        lvalue = boiler_temperature(lrow.requested_power_kw, baseline, obs)["mapped_temperature_c"]
        rvalue = boiler_temperature(rrow.requested_power_kw, baseline, obs)["mapped_temperature_c"]
        counterfactual.append(lrow.written_on > 0.5 and rrow.written_on > 0.5 and abs(lvalue - rvalue) > TOLERANCE)
    result["same_observation_quantity_sensitive"] = counterfactual
    return result, comparison_counts(result)


def comparison_counts(result: pd.DataFrame) -> dict:
    flags = [c for c in result if c.startswith(("different_", "same_")) or c == "chain"]
    if "forecast_to_physics_chain" in result:
        flags.append("forecast_to_physics_chain")
    step_counts = {c: int(result[c].sum()) for c in flags}
    period_counts = {c: int(result.groupby("period")[c].any().sum()) for c in flags}
    return {
        "denominator_steps": len(result),
        "denominator_periods": result.period.nunique(),
        "step_counts": step_counts,
        "period_counts_any_step": period_counts,
        "period_fractions": {c: n / result.period.nunique() for c, n in period_counts.items()},
    }


def differing_forecast_periods(left: pd.DataFrame, right: pd.DataFrame) -> dict[int, bool]:
    """Track changed forecasts over their actual delivery windows, including forward products."""
    keys = ["market_id", "time", "product_type", "lead_time"]
    columns = [f"forecast_point_kw_{name}" for name in SELECTED_AGENTS]
    left = left.loc[left.record_type == "clearing", keys + columns]
    right = right.loc[right.record_type == "clearing", keys + columns]
    paired = left.merge(
        right, on=keys, suffixes=("_left", "_right"), validate="one_to_one", how="outer", indicator=True
    )
    if not paired["_merge"].eq("both").all():
        raise RuntimeError("Forecast comparisons have mismatched issue/product identities")
    changed = np.zeros(len(paired), dtype=bool)
    for column in columns:
        lvalue, rvalue = paired[f"{column}_left"], paired[f"{column}_right"]
        if not lvalue.isna().equals(rvalue.isna()):
            raise RuntimeError("Forecast comparisons have mismatched agent coverage")
        changed |= (lvalue - rvalue).abs().fillna(0).to_numpy() > TOLERANCE
    periods = dict.fromkeys(range(96), False)
    for row in paired.loc[changed].itertuples():
        first = int((row.time + row.lead_time) / 900)
        last = int((row.time + row.lead_time + row.product_type) / 900)
        for period in range(max(0, first), min(96, last)):
            periods[period] = True
    return periods


def report(comparison: dict) -> str:
    lines = [
        "# Quantity-sensitive Boiler mechanism test",
        "",
        "Simulation only. Same 2024-11-01 UTC day, 180 s steps, 900 s periods, initial state and Ridge artifacts.",
        "C0 checks original episode columns, market/forecast logs and official evaluation; readbacks are additional.",
        "C1 changes only Boiler temperature translation; no market, forecast, accounting, FMU or live changes.",
        "",
        "| Run | Q request kWh | P mean kW | Delivered kWh | Physical h | CB gas kWh | HNHT RMSE K | "
        "Consumer B kWh | HNHT/HNLT gross B kWh | Cost EUR | CO2 kg |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|",
    ]
    for name, value in comparison["variants"].items():
        b, s, m = value["boiler"], value["system"], value["markets"]
        values = [
            b["requested_energy_kwh"],
            b["mean_requested_power_kw"],
            b["delivered_energy_kwh"],
            b["runtime_h_physical_nested"],
            b["gas_kwh"],
            s["hnht_rmse_k"],
            value["forecast_consumer_balancing_kwh"],
        ]
        lines.append(
            f"| {name} | "
            + " | ".join(f"{v:.4f}" for v in values)
            + f" | {m['HNHT']['balancing_gross_kwh']:.4f}/{m['HNLT']['balancing_gross_kwh']:.4f}"
            + f" | {s['costs_eur']:.4f} | {s['co2_kg']:.4f} |"
        )
    lines += [
        "",
        "## Mechanism associations",
        "",
        "Counts are periods with at least one differing control transition, not independent observations.",
    ]
    for name, value in comparison["pairs"].items():
        lines.append(f"- {name}: {json.dumps(value['period_counts_any_step'], sort_keys=True)}")
    lines += [
        "",
        "## Evidence limits",
        "",
        "Forecast scores remain per agent and product/lead identity in comparison.json; no pooled-horizon claim.",
        "A chain count associates forecast variants, shared-market allocation, action and physical response.",
        "It is not an exclusive consumer-to-Boiler causal match or proof of exact energy tracking.",
        "Fixed-observation replay separately checks whether differing power requests change the local mapping.",
        "Endpoint integration excludes reset and agrees with the existing Boiler settlement ledger.",
        "Positive delivery error means physical overdelivery; relative errors are undefined at zero request.",
        "Costs/CO2/temperature use existing official formulas. Structural balancing stays separate.",
        "Levels 1-5: forecast errors; allocations; written/selected actions; physical output; official KPIs.",
        "No guaranteed cost improvement, broader scenario generalization or real-system deployment claim.",
        "Real write permissions, allowable setpoint rates and complete PLC protections remain UNKNOWN.",
        "",
    ]
    return "\n".join(lines)


def run_or_reuse(root: Path, command: list[str], name: str, *, resume: bool) -> Path:
    directory = root / "per_run" / name
    if not resume or not directory.exists():
        return execute_variant(root, command, name)
    if json.loads((directory / "command.json").read_text())["command"] != command:
        raise RuntimeError(f"Cannot reuse {name}: command differs")
    required = ["baseline_000-01_episode.csv", "baseline_000-01_episode_evaluation.json", "baseline_bidding_log.csv"]
    if "--boiler-diagnostics" in command:
        required.append("baseline_boiler_dispatch.csv")
    if any(not (directory / file).exists() for file in required):
        raise RuntimeError(f"Cannot reuse incomplete {name}; preserve it and choose a fresh experiment name")
    episode = pd.read_csv(directory / required[0], sep=";", decimal=",")
    if len(episode) != 481 or episode.terminate_step.iloc[-1] != 0:
        raise RuntimeError(f"Cannot reuse incomplete {name}")
    return directory


def resume_manifest(original: dict, current: dict, analysis_path: str) -> tuple[dict, dict]:
    if original["status"] == "complete":
        raise RuntimeError("Completed experiments are immutable; choose a fresh name")
    if original["commands"] != current["commands"] or original["reference_hashes"] != current["reference_hashes"]:
        raise RuntimeError("Resume commands or reference artifacts differ from preregistration")
    runtime_hashes = {p: digest for p, digest in original["source_hashes"].items() if p != analysis_path}
    hashes = current["source_hashes"]
    if set(hashes) != set(original["source_hashes"]) or any(hashes.get(p) != d for p, d in runtime_hashes.items()):
        raise RuntimeError("Resume would change simulation inputs or implementation")
    original.setdefault("analysis_revisions", []).append(
        {
            "analysis_sha256": hashes[analysis_path],
            "simulation_hashes_unchanged": True,
            "note": "Analysis-only continuation; original source_hashes and completed simulation artifacts retained",
        }
    )
    return original, runtime_hashes


def evaluate_pairs(root: Path, traces: dict, comparison: dict) -> None:
    pairs = [(f"C0_{v}", f"C1_{v}") for v in VARIANTS]
    pairs.extend(combinations([f"C1_{v}" for v in VARIANTS], 2))
    for left, right in pairs:
        name = f"{left}_vs_{right}"
        trace, _ = comparison_trace(traces[left], traces[right])
        forecasts = differing_forecast_periods(
            pd.read_csv(root / "per_run" / left / "baseline_bidding_log.csv"),
            pd.read_csv(root / "per_run" / right / "baseline_bidding_log.csv"),
        )
        trace["different_forecast_exposure"] = trace.period.map(forecasts)
        trace["forecast_to_physics_chain"] = (
            trace.chain & trace.different_forecast_exposure & trace.same_observation_quantity_sensitive
        )
        trace.to_csv(root / f"{name}.csv", index=False)
        comparison["pairs"][name] = comparison_counts(trace)
        trace.loc[trace.forecast_to_physics_chain if left.startswith("C1") else trace.chain].head(5).to_csv(
            root / f"{name}_representatives.csv", index=False
        )
    forecast_pairs = [value for name, value in comparison["pairs"].items() if name.startswith("C1")]
    comparison["mechanism_chain_observed"] = any(
        v["step_counts"]["forecast_to_physics_chain"] > 0 for v in forecast_pairs
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series-name", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument(
        "--resume", action="store_true", help="Reuse complete runs; preserve original runtime provenance."
    )
    args = parser.parse_args()
    results = (HEATING_NETWORKS_ROOT / "results").resolve()
    root = (results / args.series_name).resolve()
    if not root.is_relative_to(results) or root == results:
        raise ValueError("Results must remain within the heating-network results directory")
    if args.resume and not args.execute:
        raise ValueError("--resume requires --execute")
    if not args.resume:
        root.mkdir(parents=True, exist_ok=False)
    reference = results / REFERENCE_SERIES
    models = reference / "models"
    commands = {"gate_B0": evaluation_command(args.series_name, "gate_B0", "current", models)}
    commands["gate_B0"].extend(("--boiler-dispatch-mode", "fixed_temperature"))
    for mode, dispatch in (("C0", "fixed_temperature"), ("C1", "quantity_temperature")):
        for variant, provider in VARIANTS.items():
            name = f"{mode}_{variant}"
            commands[name] = evaluation_command(args.series_name, name, provider, models)
            commands[name].extend(("--boiler-dispatch-mode", dispatch, "--boiler-diagnostics"))
    implementation = [
        Path(__file__),
        Path(__file__).with_name("evaluate.py"),
        HEATING_NETWORKS_ROOT / "controller/mbc_controller.py",
        HEATING_NETWORKS_ROOT / "heating_network_utils/action_maps.py",
        HEATING_NETWORKS_ROOT / "heating_network_utils/boiler_dispatch.py",
    ]
    inputs = [
        MBC_AGENTS_CONFIG_PATH,
        HEATING_NETWORKS_ROOT / "experiments/mbc/config.json",
        HEATING_NETWORKS_ROOT / "experiments/mbc/state_variables.csv",
        HEATING_NETWORKS_ROOT / "data/ETAFactory_HNHT_HNLT_ScenarioData.csv",
        HEATING_NETWORKS_ROOT / "environment/eta_heating_networks.fmu",
        HEATING_NETWORKS_ROOT / "environment/fmu_parameters/fmu_params_baseline.json",
        *sorted(models.glob("*.json")),
        *implementation,
    ]
    hashes = {str(p.relative_to(REPO_ROOT)): sha256(p) for p in inputs}
    manifest = {
        "status": "preregistered",
        "simulation_only": True,
        "commands": commands,
        "source_hashes": hashes,
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip(),
        "reference": str(reference),
        "minimum_flow_m3_h": 0.01,
        "mechanism_tolerance": TOLERANCE,
        "reference_hashes": {
            str(p.relative_to(reference)): sha256(p)
            for p in reference.glob("per_run/*/baseline*")
            if p.suffix in (".csv", ".json")
        },
    }
    if args.resume:
        original = json.loads((root / "manifest.json").read_text())
        analysis_path = str(Path(__file__).relative_to(REPO_ROOT))
        manifest, hashes = resume_manifest(original, manifest, analysis_path)
    save_json(root / "manifest.json", manifest)
    if not args.execute:
        return
    directory = run_or_reuse(root, commands["gate_B0"], "gate_B0", resume=args.resume)
    gate = baseline_gate(reference / "per_run/B0", directory)
    save_json(root / "baseline_gate.json", gate)
    config = json.loads(MBC_AGENTS_CONFIG_PATH.read_text())
    comparison = {"baseline_gate": gate, "variants": {}, "pairs": {}, "diagnostic_gates": {}}
    traces = {}
    for name, command in commands.items():
        if name == "gate_B0":
            continue
        if any(sha256(REPO_ROOT / path) != digest for path, digest in hashes.items()):
            raise RuntimeError("Preregistered implementation or input changed")
        directory = run_or_reuse(root, command, name, resume=args.resume)
        if name.startswith("C0"):
            comparison["diagnostic_gates"][name] = diagnostic_gate(reference / "per_run" / name[3:], directory)
            save_json(root / "diagnostic_gates.json", comparison["diagnostic_gates"])
        data = aggregate_variant(directory, config)
        traces[name], _, data["boiler"] = boiler_trace(directory)
        if (
            name.startswith("C1")
            and data["forecast_scores"] != comparison["variants"]["C0" + name[2:]]["forecast_scores"]
        ):
            raise RuntimeError("Boiler intervention unexpectedly changed forecast scores")
        comparison["variants"][name] = data
        save_json(root / "comparison.json", comparison)
    evaluate_pairs(root, traces, comparison)
    save_json(root / "comparison.json", comparison)
    (root / "report.md").write_text(report(comparison), encoding="utf-8")
    manifest["status"] = "complete"
    save_json(root / "manifest.json", manifest)


if __name__ == "__main__":
    main()
