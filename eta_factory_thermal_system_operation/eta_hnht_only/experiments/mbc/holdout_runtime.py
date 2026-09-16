"""Execution and aggregation for the pre-registered HNHT forecast holdout."""

from __future__ import annotations

# Command-line progress belongs on stdout; subprocess return codes are checked explicitly.
# ruff: noqa: T201, PLW1510
import csv
import json
import math
import os
import statistics
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout import (
    EVALUATE_MODULE,
    EvaluationRun,
    ExperimentConfig,
    _format_timestamp,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

REPO_ROOT = Path(__file__).resolve().parents[4]
RUN_NAME = "experiment_1"


def _output_root(config: ExperimentConfig) -> Path:
    return HNHT_ROOT / "results" / config.experiment_id


def _series_name(config: ExperimentConfig, run: EvaluationRun) -> str:
    return f"{config.experiment_id}/per_run/{run.run_id}"


def _run_directory(config: ExperimentConfig, run: EvaluationRun) -> Path:
    return HNHT_ROOT / "results" / _series_name(config, run)


def build_manifest(config: ExperimentConfig, provenance: dict[str, str]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "pre-registered-before-execution",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "config_path": str(config.path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "configuration": config.raw,
        "provenance": provenance,
        "execution": {
            "simulation_only": True,
            "mbc_expect_mode": "sim",
            "runner_module": EVALUATE_MODULE,
            "isolation": "one sequential Python subprocess per window and forecast mode",
            "run_order": [run.run_id for run in config.expand_runs()],
        },
    }


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        comparable_keys = ("schema_version", "configuration", "provenance", "execution")
        if any(existing.get(key) != manifest.get(key) for key in comparable_keys):
            raise RuntimeError(f"existing manifest differs from this experiment: {path}")
        return
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def smoke_config(config: ExperimentConfig) -> ExperimentConfig:
    first = config.windows[0]
    smoke_window = replace(first, id=f"{first.id}-smoke", end=first.start + timedelta(days=1))
    di3 = next(mode for mode in config.modes if mode.id == "DI-3")
    raw = dict(config.raw)
    raw["experiment_id"] = f"{config.experiment_id}-smoke"
    raw["evaluation_windows"] = [smoke_window.as_dict()]
    raw["forecast_modes"] = [{"id": di3.id, "provider": di3.provider, "role": di3.role}]
    raw["primary_endpoint"] = "Pipeline smoke test only; no inferential endpoint."
    return replace(config, raw=raw, windows=(smoke_window,), modes=(di3,))


def evaluation_command(config: ExperimentConfig, run: EvaluationRun) -> list[str]:
    scenario_end = run.window.end + timedelta(seconds=config.raw["sampling_time_s"])
    return [
        sys.executable,
        "-m",
        EVALUATE_MODULE,
        "--forecast-provider",
        run.mode.provider,
        "--product-portfolio",
        config.raw["product_portfolio"],
        "--clearing-order",
        config.raw["clearing_order"],
        "--price-regime",
        config.raw["price_regime"],
        "--scenario-start",
        run.window.start.strftime("%Y-%m-%d %H:%M"),
        "--scenario-end",
        scenario_end.strftime("%Y-%m-%d %H:%M"),
        "--duration-days",
        str(run.window.duration_days),
        "--series-name",
        _series_name(config, run),
        "--run-name",
        RUN_NAME,
    ]


def execute_run(config: ExperimentConfig, run: EvaluationRun) -> None:
    run_dir = _run_directory(config, run)
    evaluation = run_dir / f"{RUN_NAME}_000-01_episode_evaluation.json"
    bidding = run_dir / f"{RUN_NAME}_bidding_log.csv"
    if evaluation.is_file() and bidding.is_file():
        print(f"SKIP {run.run_id}: complete outputs already exist", flush=True)
        return
    run_dir.mkdir(parents=True, exist_ok=True)
    command = evaluation_command(config, run)
    (run_dir / "command.json").write_text(json.dumps(command, indent=2) + "\n", encoding="utf-8")
    env = os.environ.copy()
    env.pop("MBC_AGENTS_CONFIG_PATH", None)
    env.pop("MBC_BIDDING_LOG_PATH", None)
    env["MBC_EXPECT_MODE"] = "sim"
    print(f"RUN  {run.run_id}: {run.window.duration_days} day(s), {run.mode.provider}", flush=True)
    with (run_dir / "run.log").open("w", encoding="utf-8") as log:
        result = subprocess.run(command, cwd=REPO_ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise subprocess.CalledProcessError(result.returncode, command)
    if not evaluation.is_file() or not bidding.is_file():
        raise RuntimeError(f"run {run.run_id} completed without required outputs")


def _float(value: str | None) -> float | None:
    try:
        parsed = float(value) if value not in (None, "") else None
    except ValueError:
        return None
    return parsed if parsed is not None and math.isfinite(parsed) else None


def _forecast_groups(path: Path, agent: str) -> dict[tuple[str, str], list[dict[str, str]]]:
    groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            groups[(row["product_type"], row["lead_time"])].append(row)
    return groups


def _forecast_metrics(rows: Iterable[dict[str, str]], agent: str, oracle: bool) -> dict[str, Any]:
    point_key = f"forecast_point_kw_{agent}"
    actual_key = f"actual_target_kw_{agent}"
    status_key = f"forecast_status_{agent}"
    fallback_key = f"forecast_fallback_from_{agent}"
    cutoff_key = f"forecast_information_cutoff_s_{agent}"
    balancing_key = f"interval_balancing_energy_{agent}"
    errors: list[float] = []
    fallback_count = 0
    causal_violations = 0
    balancing_abs = 0.0
    for row in rows:
        point, actual = _float(row.get(point_key)), _float(row.get(actual_key))
        if point is not None and actual is not None:
            errors.append(point - actual)
        fallback_count += bool(row.get(fallback_key)) or row.get(status_key, "").lower().startswith("fallback")
        cutoff, scenario_time = _float(row.get(cutoff_key)), _float(row.get("scenario_time"))
        if not oracle and cutoff is not None and scenario_time is not None and cutoff > scenario_time:
            causal_violations += 1
        balancing = _float(row.get(balancing_key))
        balancing_abs += abs(balancing) if balancing is not None else 0.0
    if not errors:
        raise RuntimeError("bidding log contains no valid forecast/target pairs")
    return {
        "forecast_count": len(errors),
        "forecast_mae_kw": statistics.fmean(abs(error) for error in errors),
        "forecast_rmse_kw": math.sqrt(statistics.fmean(error * error for error in errors)),
        "forecast_bias_kw": statistics.fmean(errors),
        "fallback_count": fallback_count,
        "causal_violation_count": causal_violations,
        "absolute_balancing_energy_sum": balancing_abs,
    }


def _value(document: dict[str, Any], section: str, key: str) -> Any:
    return document.get(section, {}).get(key, {}).get("value")


def aggregate_run(config: ExperimentConfig, run: EvaluationRun) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    run_dir = _run_directory(config, run)
    bidding = run_dir / f"{RUN_NAME}_bidding_log.csv"
    evaluation_path = run_dir / f"{RUN_NAME}_000-01_episode_evaluation.json"
    groups = _forecast_groups(bidding, config.raw["evaluation_agent_id"])
    all_rows = [row for rows in groups.values() for row in rows]
    metrics = _forecast_metrics(all_rows, config.raw["evaluation_agent_id"], run.mode.id == "DI-0")
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))
    metrics.update(
        {
            "electricity_costs_eur": _value(evaluation, "costs", "costs_energy_electrical"),
            "gas_costs_eur": _value(evaluation, "costs", "costs_energy_gas"),
            "electrical_consumption_kwh": _value(evaluation, "energy_efficiency", "energy_electrical_consumption"),
            "gas_consumption_kwh": _value(evaluation, "energy_efficiency", "energy_gas_consumption"),
            "run_id": run.run_id,
            "window_id": run.window.id,
            "window_start": _format_timestamp(run.window.start),
            "window_end": _format_timestamp(run.window.end),
            "duration_days": run.window.duration_days,
            "forecast_mode": run.mode.id,
            "forecast_provider": run.mode.provider,
            "completed_fraction_percent": _value(evaluation, "episode_progress", "completed_fraction"),
            "terminated": _value(evaluation, "episode_progress", "terminated"),
            "costs_total_eur": _value(evaluation, "costs", "costs_total"),
            "thermal_energy_produced_kwh": _value(evaluation, "energy_efficiency", "energy_thermal_produced"),
            "overall_energy_efficiency_percent": _value(evaluation, "energy_efficiency", "overall_energy_efficiency"),
            "supply_temperature_rmse_k": _value(evaluation, "security_of_supply", "rmse"),
            "temperature_limit_exceedance_h": _value(
                evaluation, "security_of_supply", "exceeded_temperature_limits_abs"
            ),
            "co2_emissions_kg": _value(evaluation, "CO2_emissions", "CO2_emissions_sum"),
        }
    )
    products = []
    for (duration, lead), rows in sorted(groups.items(), key=lambda item: tuple(map(float, item[0]))):
        item = _forecast_metrics(rows, config.raw["evaluation_agent_id"], run.mode.id == "DI-0")
        item.update(metrics | {"product_duration_s": duration, "lead_time_s": lead})
        item.update(_forecast_metrics(rows, config.raw["evaluation_agent_id"], run.mode.id == "DI-0"))
        products.append(item)
    return metrics, products
