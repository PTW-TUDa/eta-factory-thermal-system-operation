"""Regenerate the compact coupled scientific report without starting an experiment."""

from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.visualization_adapter import (
    BOILER,
    FORECAST_SERIES,
    HP,
    CoupledArtifactReader,
)
from eta_factory_thermal_system_operation.utils.visualization.actions import (
    plot_bid_to_action_timeline,
    plot_component_mechanism,
    plot_requested_vs_delivered,
)
from eta_factory_thermal_system_operation.utils.visualization.artifacts import ArtifactExporter, data_hash, file_hash
from eta_factory_thermal_system_operation.utils.visualization.comparison import plot_kpi_comparison
from eta_factory_thermal_system_operation.utils.visualization.contracts import PlotStyle
from eta_factory_thermal_system_operation.utils.visualization.forecast import (
    plot_forecast_horizon_heatmap,
    plot_forecast_timeline,
)
from eta_factory_thermal_system_operation.utils.visualization.market import plot_market_balance

LABELS = {
    "B0": "Current: future-informed heuristic",
    "F1": "Persistence",
    "F2": "Ridge",
    "F3": "Oracle: non-deployable perfect foresight",
}
COLORS = {"B0": "#444444", "F1": "#0072B2", "F2": "#009E73", "F3": "#D55E00"}


def code_provenance():
    root = Path(__file__).resolve().parents[4]

    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()

    package = root / "eta_factory_thermal_system_operation"
    sources = [
        *(package / "utils/visualization").glob("*.py"),
        package / "eta_heating_networks/heating_network_utils/visualization_adapter.py",
        Path(__file__),
    ]
    return {
        "head": git("rev-parse", "HEAD"),
        "status": git("status", "--short"),
        "implementation_sha256": {str(p.relative_to(root)): file_hash(p) for p in sorted(sources)},
    }


def generate_report(results_root: Path, *, recipe_id="coupled-scientific-v1", window_s=(21600, 43200)) -> Path:
    if not recipe_id or any(
        char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in recipe_id
    ):
        raise ValueError("Recipe ID must be a single safe path component")
    if not 0 <= window_s[0] < window_s[1] <= 86400:
        raise ValueError("Window must be ordered and within the 24 h evaluation")
    data = CoupledArtifactReader(results_root).load()
    labels, colors = dict(LABELS), dict(COLORS)
    for mode in ("C0", "C1"):
        for provider in ("F1", "F2", "F3"):
            labels[f"{mode}_{provider}"] = f"{mode}: {LABELS[provider]}"
            # Mode identity remains stable across the paired mechanism panels.
            colors[f"{mode}_{provider}"] = "#0072B2" if mode == "C0" else "#D55E00"
    style = PlotStyle(labels, colors)
    missing = [
        "Raw order prices/order books",
        "Exact consumer residual-demand intermediates",
        "Full selected-command readbacks outside HP and Boiler diagnostics",
        "Calibrated storage SOC",
        "Probabilistic forecast quantiles",
        "Coupled edge-case and current paired real-system evidence",
    ]
    metadata = {
        "experiment_id": FORECAST_SERIES,
        "scenario": "2024-11-01 coupled standard scenario, UTC",
        "variants": sorted(data.kpis.frame.variant.unique()),
        "recipe_id": recipe_id,
        "recipe_version": 1,
        "source_experiment_provenance": data.provenance,
        "plotting_code": code_provenance(),
        "filters": {
            "agent": "InnerCapillaryTubeMatsSystem",
            "network": "HNLT",
            "component": HP,
            "product_duration_s": 900,
            "lead_time_s": 0,
            "boiler_component": BOILER,
        },
        "selected_time_window_s": list(window_s),
        "time_window_rule": "Prespecified CLI window, not selected by outcome",
        "unit_conversions": {"HeatPump written/selected temperature": "K - 273.15 -> degC for display only"},
        "display_rules": {
            "hp_off_sentinel": (
                "Recorded zero-K OFF sentinel becomes NaN in temperature display only; "
                "native columns and ON evidence retained"
            )
        },
        "run_contexts": [asdict(context) for context in (*data.forecast.contexts, *data.boiler_actions.contexts)],
        "signal_specs": {
            name: {column: asdict(value) for column, value in getattr(data, name).specs.items()}
            for name in ("forecast", "clearing", "settlements", "actions", "boiler_actions", "boiler_periods", "kpis")
        },
        "clock_conventions": {
            "episode": "row 0 reset; row i+1 endpoint for command i",
            "forecast": "scenario-origin issue/target seconds minus recorded market scenario offset",
            "market": "product quantity at issue; previous 900 s settlement; final reconstruction is not clearing",
            "hour": "legacy clock-of-day is never a join key",
        },
        "missing_capabilities": missing,
        "validation": data.checks,
        "plot_data_hashes": {
            name: data_hash(getattr(data, name))
            for name in ("forecast", "clearing", "settlements", "actions", "boiler_actions", "boiler_periods", "kpis")
        },
        "evidence_origin": {
            "v4_requested": "offline REPLAYED",
            "boiler_requested": "recorded dispatch",
            "selected": "recorded readback or verified alias; missing remains NaN",
            "physical_status": "component or system control status as recorded; Boiler diagnostic is burner status",
        },
    }
    exporter = ArtifactExporter(
        results_root / FORECAST_SERIES / "plots" / recipe_id, metadata=metadata, sources=data.sources
    )
    exporter.export(
        plot_forecast_timeline(
            data.forecast, network="HNLT", agent="InnerCapillaryTubeMatsSystem", duration_s=900, lead_s=0, style=style
        ),
        "forecast/timeline",
        details={"view": "delivery-window mean", "variants": list(LABELS)},
    )
    for metric in ("mae_kw", "rmse_kw"):
        exporter.export(
            plot_forecast_horizon_heatmap(data.forecast, metric=metric, style=style),
            f"forecast/horizons_{metric}",
            details={"metric": metric, "counts": data.checks["forecast_counts"]},
        )
    exporter.export(
        plot_market_balance(data.settlements, style=style),
        "market/balancing_cohorts",
        details={
            "gross": "sum(abs(component-period balance))",
            "signed": "sum(component-period balance)",
            "networks": ["HNHT", "HNLT"],
        },
    )
    exporter.export(
        plot_bid_to_action_timeline(
            data.actions,
            component=HP,
            network="HNLT",
            agent="InnerCapillaryTubeMatsSystem",
            forecasts=data.forecast,
            clearing=data.clearing,
            settlements=data.settlements,
            duration_s=900,
            lead_s=0,
            variants=("B0", "F2", "F3"),
            window_s=window_s,
            style=style,
        ),
        "actions/forecast_to_physics",
        details={
            "window_s": list(window_s),
            "association": "network/delivery period only",
            "requested": "offline replay",
        },
    )
    for provider in ("F1", "F2", "F3"):
        variants = (f"C0_{provider}", f"C1_{provider}")
        exporter.export(
            plot_component_mechanism(
                data.boiler_actions, component=BOILER, variants=variants, window_s=window_s, style=style
            ),
            f"actions/boiler_mechanism_{provider}",
            details={
                "variants": variants,
                "window_s": list(window_s),
                "intervention": "C0 fixed T vs C1 quantity-sensitive adapter",
            },
        )
        exporter.export(
            plot_requested_vs_delivered(data.boiler_periods, component=BOILER, variants=variants, style=style),
            f"physical/boiler_energy_{provider}",
            details={"variants": variants, "period_s": 900, "exact_energy_tracking_claimed": False},
        )
    metrics = [
        "costs/costs_total",
        "CO2_emissions/CO2_emissions_sum",
        "energy_efficiency/energy_gas_consumption",
        "energy_efficiency/energy_electrical_consumption",
        "security_of_supply/hnht_rmse",
        "security_of_supply/hnlt_heating_rmse",
    ]
    exporter.export(
        plot_kpi_comparison(data.kpis, metrics=metrics, variants=tuple(LABELS), style=style),
        "kpis/official_forecast_comparison",
        details={"origin": "official", "metrics": metrics},
    )
    exporter.export(
        plot_kpi_comparison(
            data.kpis,
            metrics=["balancing/HNHT/selected_consumer", "balancing/HNLT/selected_consumer"],
            variants=tuple(LABELS),
            style=style,
        ),
        "kpis/supplemental_balancing",
        details={"origin": "supplemental"},
    )
    exporter.export(
        plot_kpi_comparison(
            data.kpis,
            metrics=["boiler/absolute_delivery_error"],
            variants=tuple(v for v in labels if v.startswith("C")),
            style=style,
        ),
        "kpis/supplemental_boiler_mismatch",
        details={"origin": "supplemental"},
    )
    report = (
        "# Coupled scientific visualization V1\n\n"
        "Offline only; no simulation, provider, controller, live I/O or tracking upload.\n\n"
    )
    report += (
        "## Validation\n\n```json\n"
        + json.dumps({key: value for key, value in data.checks.items() if key != "forecast_counts"}, indent=2)
        + "\n```\n\n"
    )
    report += (
        "## Interpretation\n\nB0 is future-informed; Oracle is non-deployable. "
        "C0 physical episodes are identical despite forecast/market differences. "
        "C0/C1 is a separate adapter intervention, not a forecast-only change. "
        "Structural balancing is separate from forecast-consumer balancing. "
        "No bilateral matching or exact energy tracking is claimed.\n\n"
    )
    report += "## Figures\n\n" + "\n".join(
        f"- [{entry['name']}]({entry['files'][0]})" for entry in exporter.manifest["figures"]
    )
    report += "\n\n## Missing capabilities\n\n" + "\n".join(f"- {item}" for item in missing) + "\n"
    return exporter.finish(report)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-root", type=Path, default=Path(__file__).resolve().parents[2] / "results")
    parser.add_argument("--recipe-id", default="coupled-scientific-v1")
    parser.add_argument("--window-start-hour", type=float, default=6)
    parser.add_argument("--window-end-hour", type=float, default=12)
    args = parser.parse_args()
    path = generate_report(
        args.results_root,
        recipe_id=args.recipe_id,
        window_s=(args.window_start_hour * 3600, args.window_end_hour * 3600),
    )
    print(path)  # noqa: T201 -- explicit offline CLI result path


if __name__ == "__main__":
    main()
