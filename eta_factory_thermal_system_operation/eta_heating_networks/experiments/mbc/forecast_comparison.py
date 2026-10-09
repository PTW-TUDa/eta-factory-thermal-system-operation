"""Reproducible four-variant coupled forecast pilot, gated by exact B0 reproduction."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_configuration import (
    SELECTED_AGENTS,
    provider_configuration,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_metrics import (
    baseline_gate,
    candidate_audit,
    forecast_records,
    forecast_scores,
    settlement_metrics,
    system_metrics,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_training import (
    read_scenario,
    sha256,
    train_artifact,
    validate_source_window,
    write_artifact,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import (
    HEATING_NETWORKS_ROOT,
    MBC_AGENTS_CONFIG_PATH,
)

REPO_ROOT = HEATING_NETWORKS_ROOT.parents[1]
EVALUATE_MODULE = "eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.evaluate"
VARIANTS = (("B0", "current"), ("F1", "persistence"), ("F2", "ridge"), ("F3", "oracle"))
REFERENCE_SERIES = "sim_mbc_hnht_hnlt_accounting_20261008_corrected_v1"
EVALUATION_START = "2024-11-01 00:00"


def save_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def evaluation_command(series: str, variant: str, provider: str, model_dir: Path) -> list[str]:
    command = [
        sys.executable,
        "-B",
        "-m",
        EVALUATE_MODULE,
        "--series-name",
        variant,
        "--results-subdir",
        f"{series}/per_run",
        "--run-name",
        "baseline",
        "--scenario-start",
        EVALUATION_START,
        "--scenario-end",
        "2025-09-25 00:00",
        "--duration-hours",
        "24",
        "--forecast-provider",
        provider,
    ]
    for name in SELECTED_AGENTS:
        command.extend(("--forecast-agent", name))
    if provider == "ridge":
        command.extend(("--ridge-model-dir", str(model_dir)))
    return command


def execute_variant(root: Path, command: list[str], variant: str) -> Path:
    directory = root / "per_run" / variant
    directory.mkdir(parents=True, exist_ok=False)
    save_json(directory / "command.json", {"command": command})
    env = os.environ.copy()
    for name in ("MBC_AGENTS_CONFIG_PATH", "MBC_BIDDING_LOG_PATH"):
        env.pop(name, None)
    env["MBC_EXPECT_MODE"] = "sim"
    with (directory / "run.log").open("w", encoding="utf-8") as log:
        subprocess.run(command, cwd=REPO_ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    return directory


def aggregate_variant(directory: Path, config: dict) -> dict:
    episode = pd.read_csv(directory / "baseline_000-01_episode.csv", sep=";", decimal=",")
    if len(episode) != 481 or episode.terminate_step.iloc[-1] != 0:
        raise RuntimeError("Incomplete 24 h episode")
    bidding = pd.read_csv(directory / "baseline_bidding_log.csv")
    evaluation = json.loads((directory / "baseline_000-01_episode_evaluation.json").read_text())
    records = forecast_records(bidding, config, SELECTED_AGENTS)
    records.to_csv(directory / "forecast_records.csv", index=False)
    scores = forecast_scores(records)
    if any(score["fallback_count"] for score in scores):
        raise RuntimeError("Forecast comparison contains fallback predictions")
    market = settlement_metrics(bidding, config, SELECTED_AGENTS)
    if any(row["settlement_count"] != 96 for row in market.values()):
        raise RuntimeError("Expected 96 completed settlements per network")
    return {
        "system": system_metrics(episode, evaluation),
        "official_evaluation": evaluation,
        "markets": market,
        "forecast_scores": scores,
        "forecast_consumer_balancing_kwh": sum(m["forecast_consumer_balancing_kwh"] for m in market.values()),
    }


def relative_changes(current: dict, baseline: dict) -> dict:
    return {
        key: None if baseline[key] == 0 else (value - baseline[key]) / abs(baseline[key]) * 100
        for key, value in current.items()
    }


def refresh_saved_analysis(root: Path) -> None:
    """Refresh market summaries without changing any simulation artifacts or runtime provenance."""
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["status"] != "complete":
        raise RuntimeError("Reanalysis requires a completed comparison")
    if any(sha256(REPO_ROOT / name) != digest for name, digest in manifest["source_hashes"].items()):
        raise RuntimeError("Experiment input differs from recorded simulation provenance")
    comparison = json.loads((root / "comparison.json").read_text())
    config = json.loads(MBC_AGENTS_CONFIG_PATH.read_text())
    artifact_hashes = {}
    for name, variant in comparison["variants"].items():
        directory = root / "per_run" / name
        bidding = directory / "baseline_bidding_log.csv"
        variant["markets"] = settlement_metrics(pd.read_csv(bidding), config, SELECTED_AGENTS)
        for suffix in ("000-01_episode.csv", "000-01_episode_evaluation.json", "bidding_log.csv"):
            path = directory / f"baseline_{suffix}"
            artifact_hashes[str(path.relative_to(root))] = sha256(path)
    save_json(root / "comparison.json", comparison)
    (root / "report.md").write_text(report_text(comparison), encoding="utf-8")
    save_json(
        root / "analysis_provenance.json",
        {
            "note": "Market-wide BUY/SELL include system operators; "
            "component balancing follows existing operator exclusion.",
            "simulation_artifact_hashes": artifact_hashes,
            "analysis_implementation_hashes": {
                str(p.relative_to(REPO_ROOT)): sha256(p) for p in Path(__file__).parent.glob("forecast_*.py")
            },
        },
    )


def report_text(comparison: dict) -> str:
    lines = [
        "# Coupled HNHT/HNLT forecast pilot",
        "",
        "Single fixed 24 h window: 2024-11-01 UTC, 180 s control, unchanged initial state and controller.",
        "B0 reproduction gate passed for the full episode, evaluation JSON and bidding/settlement log.",
        "Selected: StaticHeatingSystem (small HNHT load), UnderfloorHeatingSystem, InnerCapillaryTubeMatsSystem.",
        "Inactive CentralMachineHeating/CentralMachineSupply excluded. Compressor deferred: existing Ridge clips",
        "negative-for-consumption forecasts to <= 0, incompatible with this positive injection target.",
        "OCTM/HVFA/HP/HEX/CHP/boiler/storage remain structural, unchanged and outside the intervention.",
        "",
        "Ridge: 14 preceding days, alpha=1, standardized features, direct model per (duration, lead).",
        "Targets/features/scalers fit strictly before 2024-11-01; all target windows end by that cutoff.",
        "B0 already has future scenario access. Oracle is exact mean, non-deployable, not guaranteed optimal dispatch.",
        "",
        "## System and settlement comparison",
        "",
        "| Variant | Selected-consumer abs. B kWh | HNHT gross B kWh | HNLT gross B kWh | Costs EUR | CO2 kg | "
        "HNHT RMSE K | HNLT heat RMSE K | HP h | CHP1 h | CHP2 h | Boiler h |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, data in comparison["variants"].items():
        s, m = data["system"], data["markets"]
        values = [
            data["forecast_consumer_balancing_kwh"],
            m["HNHT"]["balancing_gross_kwh"],
            m["HNLT"]["balancing_gross_kwh"],
            s["costs_eur"],
            s["co2_kg"],
            s["hnht_rmse_k"],
            s["hnlt_heating_rmse_k"],
            s["hp_runtime_h"],
            s["chp1_runtime_h"],
            s["chp2_runtime_h"],
            s["boiler_runtime_h"],
        ]
        lines.append(f"| {name} | " + " | ".join(f"{v:.4f}" for v in values) + " |")
    lines.extend(
        [
            "",
            "## Network market quantities",
            "",
            "Cleared totals include system operators; component balancing excludes operators as in the existing log.",
            "",
            "| Variant | Network | BUY kWh | SELL kWh | B+ kWh | B- kWh | "
            "Selected B kWh | Structural B kWh | Unchanged consumer B kWh |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name, data in comparison["variants"].items():
        for network, market in data["markets"].items():
            values = [
                market[key]
                for key in (
                    "cleared_buy_kwh",
                    "cleared_sell_kwh",
                    "balancing_positive_kwh",
                    "balancing_negative_kwh",
                    "forecast_consumer_balancing_kwh",
                    "structural_balancing_kwh",
                    "unchanged_consumer_balancing_kwh",
                )
            ]
            lines.append(f"| {name} | {network} | " + " | ".join(f"{v:.4f}" for v in values) + " |")
    lines.extend(
        [
            "",
            "## Forecast errors by horizon",
            "",
            "Aggregate over the same three agents within each horizon; no cross-horizon pooling.",
            "",
            "| Variant | Duration s | Lead s | n | MAE kW | RMSE kW |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, data in comparison["variants"].items():
        for score in data["forecast_scores"]:
            if "agent" not in score:
                lines.append(
                    f"| {name} | {score['product_duration_s']} | {score['lead_time_s']} | {score['count']} | "
                    f"{score['mae_kw']:.6f} | {score['rmse_kw']:.6f} |"
                )
    lines.extend(
        [
            "",
            "## Changes versus B0",
            "",
            "| Variant | Selected B % | HNHT gross B % | HNLT gross B % | Cost % | CO2 % |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, data in comparison["variants"].items():
        changes = data["relative_change_percent"]
        values = [
            changes[k]
            for k in (
                "forecast_consumer_balancing_kwh",
                "hnht_gross_balancing_kwh",
                "hnlt_gross_balancing_kwh",
                "costs_eur",
                "co2_kg",
            )
        ]
        lines.append(f"| {name} | " + " | ".join("n/a" if v is None else f"{v:+.4f}" for v in values) + " |")
    lines.extend(
        [
            "",
            "## Interpretation limits",
            "",
            "Balancing is summed as abs(component, settled 900 s period), not abs(net daily balance).",
            "BUY/SELL totals use settled product portions once; forward bids are not added repeatedly.",
            "Positive B = (SELL - BUY) - (physical injection - withdrawal); structural B remains separate.",
            "Forecast truth is the raw scenario window mean, not the residual bid or FMU-integrated energy.",
            "Minute scenario means differ from 180 s physical endpoint integration; even exact forecasts can balance.",
            "Temperature RMSE is the official one-sided deficit/excess metric; MAE applies the same error",
            "and full episode sample scope. Cooling zero means no excess, not proof of a tested cooling regime.",
            "Runtime is actual ON duration excluding the reset row; HP uses physical compressor status.",
            "Costs/CO2/RMSE retain official JSON rounding; no KPI formulas changed.",
            "This is one intervention on one day, not a general causal claim or evidence of Ridge superiority.",
            "See comparison.json for per-agent/horizon scores, network BUY/SELL/positive/negative B,",
            "component balances, all system KPIs and relative changes; manifest.json for provenance.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series-name", required=True)
    parser.add_argument("--execute", action="store_true", help="Run four live=False episodes after the B0 gate.")
    args = parser.parse_args()
    root = (HEATING_NETWORKS_ROOT / "results" / args.series_name).resolve()
    results = (HEATING_NETWORKS_ROOT / "results").resolve()
    if not root.is_relative_to(results) or root == results:
        raise ValueError("Series must be inside the heating-network results directory")
    root.mkdir(parents=True, exist_ok=False)
    config = json.loads(MBC_AGENTS_CONFIG_PATH.read_text())
    source = HEATING_NETWORKS_ROOT / "data" / "ETAFactory_HNHT_HNLT_ScenarioData.csv"
    scenario = read_scenario(source)
    start = pd.Timestamp(EVALUATION_START, tz="UTC")
    validate_source_window(scenario, start - pd.Timedelta(days=21), start + pd.Timedelta(hours=27))
    reference = results / REFERENCE_SERIES
    audit = candidate_audit(scenario, reference, config, start)
    included = tuple(item["agent"] for item in audit if item["classification"] == "A: include")
    if set(included) != set(SELECTED_AGENTS):
        raise RuntimeError("Selected agents no longer match the fixed candidate audit")
    save_json(root / "candidate_audit.json", {"candidates": audit})
    paths = [
        MBC_AGENTS_CONFIG_PATH,
        HEATING_NETWORKS_ROOT / "experiments/mbc/config.json",
        HEATING_NETWORKS_ROOT / "experiments/mbc/state_variables.csv",
        source,
        HEATING_NETWORKS_ROOT / "environment/eta_heating_networks.fmu",
        HEATING_NETWORKS_ROOT / "environment/fmu_parameters/fmu_params_baseline.json",
    ]
    manifest = {
        "schema_version": 1,
        "status": "preregistered",
        "simulation_only": True,
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip(),
        "git_diff": subprocess.check_output(["git", "diff", "--stat"], cwd=REPO_ROOT, text=True),
        "python_version": sys.version,
        "implementation_hashes": {str(p.relative_to(REPO_ROOT)): sha256(p) for p in Path(__file__).parent.glob("*.py")},
        "reference_hashes": {p.name: sha256(p) for p in reference.glob("baseline*.csv")},
        "selected_agents": list(SELECTED_AGENTS),
        "evaluation_start_utc": start.isoformat(),
        "duration_hours": 24,
        "sampling_time_s": 180,
        "reference": str(reference),
        "source_hashes": {str(p.relative_to(REPO_ROOT)): sha256(p) for p in paths},
        "training_days": 14,
        "training_cutoff_utc": start.isoformat(),
        "ridge_alpha": 1.0,
        "commands": {v: evaluation_command(args.series_name, v, p, root / "models") for v, p in VARIANTS},
    }
    save_json(root / "manifest.json", manifest)
    if not args.execute:
        return
    variants = {}
    for variant, provider in VARIANTS:
        if any(sha256(p) != manifest["source_hashes"][str(p.relative_to(REPO_ROOT))] for p in paths):
            raise RuntimeError("Experiment inputs changed after preregistration")
        if variant == "F2":
            for agent in config["agents"]:
                if agent["name"] in SELECTED_AGENTS:
                    signal = agent["config"]["model_config"]["model_parameters"]["demand_signal"]
                    artifact = train_artifact(scenario, signal, start, source_hash=sha256(source))
                    write_artifact(root / "models" / f"{agent['name']}.json", artifact)
        configured = provider_configuration(config, provider, SELECTED_AGENTS, root / "models", EVALUATION_START)
        save_json(root / f"{variant}_agents_config.json", configured)
        directory = execute_variant(root, manifest["commands"][variant], variant)
        if variant == "B0":
            gate = baseline_gate(reference, directory)
            save_json(root / "baseline_gate.json", gate)
        variants[variant] = aggregate_variant(directory, config)
    baseline = variants["B0"]
    for data in variants.values():
        current = data["system"] | {
            "forecast_consumer_balancing_kwh": data["forecast_consumer_balancing_kwh"],
            "hnht_gross_balancing_kwh": data["markets"]["HNHT"]["balancing_gross_kwh"],
            "hnlt_gross_balancing_kwh": data["markets"]["HNLT"]["balancing_gross_kwh"],
        }
        base = baseline["system"] | {
            "forecast_consumer_balancing_kwh": baseline["forecast_consumer_balancing_kwh"],
            "hnht_gross_balancing_kwh": baseline["markets"]["HNHT"]["balancing_gross_kwh"],
            "hnlt_gross_balancing_kwh": baseline["markets"]["HNLT"]["balancing_gross_kwh"],
        }
        data["relative_change_percent"] = relative_changes(current, base)
    comparison = {
        "schema_version": 1,
        "baseline_gate": gate,
        "selected_agents": list(SELECTED_AGENTS),
        "variants": variants,
    }
    save_json(root / "comparison.json", comparison)
    (root / "report.md").write_text(report_text(comparison), encoding="utf-8")
    manifest["status"] = "complete"
    manifest["model_hashes"] = {p.name: sha256(p) for p in (root / "models").glob("*.json")}
    save_json(root / "manifest.json", manifest)


if __name__ == "__main__":
    main()
