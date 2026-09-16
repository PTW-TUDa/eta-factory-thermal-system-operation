"""Command-line entry point for the pre-registered HNHT forecast holdout."""

from __future__ import annotations

# This module is a command-line report surface.
# ruff: noqa: T201
import argparse
import csv
import json
import statistics
from pathlib import Path
from typing import Any

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout import (
    CONFIG_PATH,
    load_config,
    validate_inputs,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout_runtime import (
    REPO_ROOT,
    _output_root,
    aggregate_run,
    build_manifest,
    evaluation_command,
    execute_run,
    smoke_config,
    write_manifest,
)


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise RuntimeError(f"refusing to write empty result table: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _summary(run_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    mode_ids = list(dict.fromkeys(row["forecast_mode"] for row in run_rows))
    for mode_id in mode_ids:
        rows = [row for row in run_rows if row["forecast_mode"] == mode_id]
        maes = [float(row["forecast_mae_kw"]) for row in rows]
        result.append(
            {
                "forecast_mode": mode_id,
                "forecast_provider": rows[0]["forecast_provider"],
                "n_windows": len(rows),
                "mae_mean_kw": statistics.fmean(maes),
                "mae_median_kw": statistics.median(maes),
                "mae_sample_std_kw": statistics.stdev(maes) if len(maes) > 1 else 0.0,
                "rmse_mean_kw": statistics.fmean(float(row["forecast_rmse_kw"]) for row in rows),
                "bias_mean_kw": statistics.fmean(float(row["forecast_bias_kw"]) for row in rows),
                "fallback_count_total": sum(int(row["fallback_count"]) for row in rows),
                "causal_violation_count_total": sum(int(row["causal_violation_count"]) for row in rows),
            }
        )
    return result


def _di3_vs_di1(run_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_window = {(row["window_id"], row["forecast_mode"]): row for row in run_rows}
    result = []
    for window_id in dict.fromkeys(row["window_id"] for row in run_rows):
        di1, di3 = by_window.get((window_id, "DI-1")), by_window.get((window_id, "DI-3"))
        if di1 is None or di3 is None:
            continue
        baseline, learned = float(di1["forecast_mae_kw"]), float(di3["forecast_mae_kw"])
        difference = learned - baseline
        result.append(
            {
                "window_id": window_id,
                "di1_mae_kw": baseline,
                "di3_mae_kw": learned,
                "di3_minus_di1_mae_kw": difference,
                "di3_relative_mae_improvement": 1.0 - learned / baseline if baseline else "",
                "di3_better_than_di1": learned < baseline,
            }
        )
    return result


def aggregate(config, provenance: dict[str, str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    run_rows: list[dict[str, Any]] = []
    product_rows: list[dict[str, Any]] = []
    for run in config.expand_runs():
        metrics, products = aggregate_run(config, run)
        metrics.update(provenance)
        for row in products:
            row.update(provenance)
        run_rows.append(metrics)
        product_rows.extend(products)
    output = _output_root(config)
    _write_csv(output / "run_metrics.csv", run_rows)
    _write_csv(output / "product_metrics.csv", product_rows)
    _write_csv(output / "summary.csv", _summary(run_rows))
    comparisons = _di3_vs_di1(run_rows)
    if comparisons:
        _write_csv(output / "di3_vs_di1.csv", comparisons)
    analysis = {
        "primary_endpoint": config.raw["primary_endpoint"],
        "claim_boundary": config.raw["claim_boundary"],
        "summary": _summary(run_rows),
        "di3_vs_di1": comparisons,
    }
    (output / "analysis.json").write_text(json.dumps(analysis, indent=2) + "\n", encoding="utf-8")
    return run_rows, comparisons


def _registered_provenance(path: Path, current: dict[str, str]) -> dict[str, str]:
    if not path.is_file():
        raise FileNotFoundError(f"cannot aggregate without an existing manifest: {path}")
    registered = json.loads(path.read_text(encoding="utf-8"))["provenance"]
    for key in ("scenario_sha256", "model_artifact_sha256", "fmu_artifact_sha256"):
        if registered[key] != current[key]:
            raise RuntimeError(f"current artifact does not match registered provenance: {key}")
    return registered


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--smoke", action="store_true", help="Run W01 DI-3 for one day")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print commands without simulations")
    parser.add_argument("--aggregate-only", action="store_true", help="Aggregate existing complete outputs")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config.resolve())
    if args.smoke:
        config = smoke_config(config)
    provenance = validate_inputs(config, REPO_ROOT)
    output = _output_root(config)
    if args.aggregate_only:
        provenance = _registered_provenance(output / "manifest.json", provenance)
    write_manifest(output / "manifest.json", build_manifest(config, provenance))
    if args.dry_run:
        for run in config.expand_runs():
            print(" ".join(evaluation_command(config, run)))
        return
    if not args.aggregate_only:
        for run in config.expand_runs():
            execute_run(config, run)
    run_rows, comparisons = aggregate(config, provenance)
    print(f"Aggregated {len(run_rows)} runs in {output}")
    for row in comparisons:
        print(f"{row['window_id']}: DI-3 - DI-1 MAE = {float(row['di3_minus_di1_mae_kw']):.4f} kW")


if __name__ == "__main__":
    main()
