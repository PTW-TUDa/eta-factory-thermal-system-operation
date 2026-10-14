"""Regenerate the compact coupled scientific report without starting an experiment."""

from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_single_run import (
    generate_single_report,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.visualization_adapter import (
    BOILER,
    FORECAST_SERIES,
    HP,
    CoupledArtifactReader,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.visualization_run_adapter import (
    detect_input_mode,
)
from eta_factory_thermal_system_operation.utils.visualization.actions import (
    plot_bid_to_action_timeline,
    plot_component_mechanism,
    plot_requested_vs_delivered,
)
from eta_factory_thermal_system_operation.utils.visualization.artifacts import ArtifactExporter, data_hash, file_hash
from eta_factory_thermal_system_operation.utils.visualization.comparison import plot_kpi_comparison
from eta_factory_thermal_system_operation.utils.visualization.contracts import PlotStyle
from eta_factory_thermal_system_operation.utils.visualization.diagnostics import (
    plot_chain_collapse,
    plot_transfer_relations,
)
from eta_factory_thermal_system_operation.utils.visualization.forecast import (
    plot_forecast_horizon_heatmap,
    plot_forecast_timeline,
)
from eta_factory_thermal_system_operation.utils.visualization.market import (
    plot_agent_allocation,
    plot_agent_bids,
    plot_allocation_stack,
    plot_balancing_magnitude,
    plot_component_balance,
    plot_cumulative_balance,
    plot_market_balance,
    plot_market_products,
    plot_market_timeline,
)
from eta_factory_thermal_system_operation.utils.visualization.physical import (
    plot_component_dispatch,
    plot_component_power,
    plot_network_temperatures,
)
from eta_factory_thermal_system_operation.utils.visualization.style import PROVIDER_LABELS

LABELS = dict(PROVIDER_LABELS)
COLORS = {"B0": "#444444", "F1": "#0072B2", "F2": "#009E73", "F3": "#D55E00"}


def code_provenance():
    root = Path(__file__).resolve().parents[4]

    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()

    package = root / "eta_factory_thermal_system_operation"
    sources = [
        *(package / "utils/visualization").glob("*.py"),
        package / "eta_heating_networks/heating_network_utils/visualization_adapter.py",
        package / "eta_heating_networks/heating_network_utils/visualization_run_adapter.py",
        package / "eta_heating_networks/experiments/mbc/plot_single_run.py",
        Path(__file__),
    ]
    return {
        "head": git("rev-parse", "HEAD"),
        "status": git("status", "--short"),
        "implementation_sha256": {str(p.relative_to(root)): file_hash(p) for p in sorted(sources)},
    }


def _validate_recipe_args(recipe_id, window_s, *, duration_s=86400):
    if not recipe_id or any(
        char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in recipe_id
    ):
        raise ValueError("Recipe ID must be a single safe path component")
    if not 0 <= window_s[0] < window_s[1] <= duration_s:
        raise ValueError("Window must be ordered and within the recorded evaluation")


def generate_report(
    results_root: Path,
    *,
    recipe_id="coupled-scientific-v1",
    window_s=None,
    recipe_version=1,
    input_mode="auto",
    run_name=None,
) -> Path:
    mode = detect_input_mode(results_root, input_mode=input_mode, run_name=run_name)
    if mode == "single-run":
        if recipe_version != 2:
            raise ValueError("Native single-run input requires --recipe-version 2")
        # Validate ID before input loading; actual window bounds come from saved run timing.
        _validate_recipe_args(recipe_id, (0, 1))
        data = CoupledArtifactReader(results_root).load_single_run(run_name=run_name)
        window = window_s or (0, data.duration_s)
        _validate_recipe_args(recipe_id, window, duration_s=data.duration_s)
        return generate_single_report(
            data, recipe_id=recipe_id, window_s=window, supplied_root=results_root, plotting_code=code_provenance()
        )
    if run_name is not None:
        raise ValueError("--run-name is for single-run input, not historical cohort selection")
    window_s = window_s or (21600, 43200)
    _validate_recipe_args(recipe_id, window_s)
    if recipe_version == 2:
        return generate_v2_report(results_root, recipe_id=recipe_id, window_s=window_s)
    if recipe_version != 1:
        raise ValueError("Recipe version must be 1 or 2")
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


def scientific_review(data):
    """Summarize saved evidence checks, not new simulation/KPI definitions."""
    clearing = data.baseline.clearing.frame
    hourly = clearing[(clearing.network == "HNLT") & (clearing.variant == "F2") & (clearing.duration_s == 3600)]
    products = hourly.groupby("lead_s")[["bid_buy_kwh", "bid_sell_kwh", "cleared_buy_kwh", "cleared_sell_kwh"]].sum()
    settlement = data.baseline.settlements.frame
    selected = settlement[settlement.cohort == "selected_consumer"].copy()
    selected["gross_kwh"] = selected.balance_kwh.abs()
    temperatures = data.temperatures.frame
    initial = temperatures[(temperatures.variant == "F2") & (temperatures.network == "HNHT")].iloc[:3]
    return {
        "classification": (
            "LABEL/PRESENTATION BUG; PLOT/FILTER BUG fixed: "
            "standalone categorical balances excluded from time-axis clipping; "
            "no DATA or ADAPTER defect demonstrated"
        ),
        "hnlt_hourly_product_classification": "SOURCE BEHAVIOR",
        "hnlt_hourly_totals_kwh": {str(int(lead)): row.to_dict() for lead, row in products.iterrows()},
        "hnlt_hourly_explanation": (
            "60/60 has BUY bids but no SELL bids; 60/120 SELL is Compressor residual injection. "
            "Saved HEX hourly allocations [1,0,0] disable both future leads; HVFA hourly SELL allocations are zero. "
            "Signed residual-demand coverage accounts for overlapping previously cleared products. "
            "Labels and filters match the native product_type/lead_time; no market change."
        ),
        "selected_consumer_gross_kwh_both_networks": selected.groupby("variant").gross_kwh.sum().to_dict(),
        "initial_hnht": initial[["time_s", "endpoint_s", "upper_c", "heating_target_c", "heating_error_k"]].to_dict(
            "records"
        ),
        "initial_hnht_explanation": (
            "Reset 60 degC excluded; first physical endpoint at 180 s is 47.231730 degC, error 7.768270 K. "
            "Second endpoint error 2.784174 K; first recovery at 540 s. Startup transient retained in KPIs. "
            "Legacy hour labels the interval start; the plot uses actual endpoint, not legacy hour."
        ),
        "hnlt_mode_rule": "Active mode emphasized in display; both existing evaluator error arrays retained unchanged",
        "provider_caveats": "B0 future-informed, not causal; F1 causal reference; F3 non-deployable perfect foresight",
        "allocation_origin": (
            "Consumer delivery slots remain un-decomposed: saved origin table covers structural components only"
        ),
        "collapse_D": (
            "Native D includes binary local-request loss as well as fixed-temperature adapter loss; "
            "not all D is adapter-only"
        ),
        "physical_boundary": (
            "HP source not independently metered; HEX one-sided meter does not measure losses; ON is not heat transfer"
        ),
    }


def generate_v2_report(results_root: Path, *, recipe_id, window_s) -> Path:
    _validate_recipe_args(recipe_id, window_s)
    data = CoupledArtifactReader(results_root).load_v2()
    base = data.baseline
    labels, colors = dict(LABELS), dict(COLORS)
    for mode, color in (("C0", "#0072B2"), ("C1", "#D55E00")):
        for provider in ("F1", "F2", "F3"):
            labels[f"{mode}_{provider}"] = f"{mode}: {LABELS[provider]}"
            colors[f"{mode}_{provider}"] = color
    style = PlotStyle(labels, colors)
    view_map = {
        "clearing": base.clearing,
        "settlements": base.settlements,
        "actions": base.actions,
        "boiler_actions": base.boiler_actions,
        "boiler_periods": base.boiler_periods,
        "dispatch": data.dispatch,
        "powers": data.powers,
        "temperatures": data.temperatures,
        "collapse": data.collapse,
    }
    missing = [
        "No individual bid prices/order books/bilateral matches",
        "Missing non-HP/non-Boiler SELECTED readbacks are not reconstructed",
        "No separate measured HP source-side heat meter or measured HEX losses",
        "Boiler baseline status is system ON, not physical burner ON",
        "No calibrated SOC, quantiles, edge-case/paired-real/RL artifact recipe",
        "No runtime E/F collapse evidence from different written actions",
    ]
    metadata = {
        "recipe_version": 2,
        "scientific_revision": "2.1",
        "recipe_id": recipe_id,
        "experiment_id": FORECAST_SERIES,
        "source_experiment_provenance": base.provenance,
        "plotting_code": code_provenance(),
        "variant_filters": {
            "market_comparison": ["F1", "F2", "F3"],
            "physical": ["F2"],
            "audit": ["F2", "F3"],
            "boiler_transfer": ["C0_F2", "C1_F2"],
        },
        "networks": ["HNHT", "HNLT"],
        "products_s": [[900, 0], [3600, 0], [3600, 3600], [3600, 7200]],
        "component_selection": sorted(data.dispatch.frame.component.unique()),
        "selected_time_window_s": list(window_s),
        "window_use": "V1 CLI window recorded; V2 overview/relations use complete 24 h evidence",
        "time_views": "issue-time full-product quantity vs delivery-time allocated slots, never summed together",
        "physical_time": "row 0 excluded; command intervals paired with subsequent recorded endpoints",
        "run_contexts": [asdict(c) for c in base.forecast.contexts],
        "signal_specs": {
            name: {key: asdict(value) for key, value in view.specs.items()} for name, view in view_map.items()
        },
        "plot_data_hashes": {name: data_hash(view) for name, view in view_map.items()},
        "validation": data.checks,
        "missing_capabilities": missing,
        "scientific_review": scientific_review(data),
        "figure_profiles": {
            "publication": [
                "market/timeline_HNHT",
                "market/timeline_HNLT",
                "market/supplier_stack",
                "market/balancing_magnitude",
                "market/cumulative_consumer_balance",
                "actions/collapse",
                "actions/hp_transfer",
                "actions/boiler_transfer",
                "actions/boiler_energy_transfer",
                "physical/dispatch",
                "network/temperatures_HNHT",
                "network/temperatures_HNLT",
            ],
            "engineering": (
                "All generated figures retained; products, per-agent allocation and full power/balance details"
            ),
        },
        "evidence_kinds": {
            "dispatch": "recorded component/system status and storage loading, not selected backfill",
            "collapse": "saved consumer products and separate component-step/period cohorts",
            "audit_requests": "REPLAYED, no new replay execution",
            "boiler_requests": "recorded dispatch; C0/C1 kept separate",
            "power": "native signed kW; declared pump sums; no aggregate/constituent double-count",
            "temperatures": "existing evaluator targets and one-sided error helpers; no new KPI",
        },
    }
    exporter = ArtifactExporter(
        results_root / FORECAST_SERIES / "plots" / recipe_id, metadata=metadata, sources=data.sources
    )

    def export(figure, name, **details):
        exporter.export(figure, name, details=details)

    for network in ("HNHT", "HNLT"):
        export(
            plot_market_timeline(base.clearing, network=network, variant="F2", duration_s=900, lead_s=0, style=style),
            f"market/timeline_{network}",
            network=network,
            variant="F2",
            duration_s=900,
            lead_s=0,
            time_view="issue",
        )
    agents = ("UnderfloorHeatingSystem", "InnerCapillaryTubeMatsSystem")
    export(
        plot_agent_bids(
            base.clearing, network="HNLT", variant="F2", agents=agents, duration_s=900, lead_s=0, style=style
        ),
        "market/agent_bids",
        network="HNLT",
        variant="F2",
        agents=agents,
        duration_s=900,
        lead_s=0,
    )
    export(
        plot_agent_allocation(base.settlements, network="HNLT", variant="F2", agents=agents, style=style),
        "market/agent_allocations",
        network="HNLT",
        variant="F2",
        agents=agents,
        time_view="delivery",
    )
    export(
        plot_allocation_stack(base.settlements, network="HNHT", variant="F2", side="sell", style=style),
        "market/supplier_stack",
        network="HNHT",
        side="sell",
        time_view="delivery",
    )
    for time_view in ("issue", "delivery"):
        view = base.clearing if time_view == "issue" else base.settlements
        export(
            plot_market_products(
                view,
                network="HNLT",
                variants=("F1", "F2", "F3"),
                time_view=time_view,
                products=((900, 0), (3600, 0), (3600, 3600), (3600, 7200)),
                style=style,
            ),
            f"market/products_{time_view}",
            network="HNLT",
            variants=["F1", "F2", "F3"],
            time_view=time_view,
        )
    export(plot_market_balance(base.settlements, style=style), "market/cohort_balance", networks=["HNHT", "HNLT"])
    export(
        plot_balancing_magnitude(base.settlements, style=style), "market/balancing_magnitude", networks=["HNHT", "HNLT"]
    )
    export(
        plot_component_balance(base.settlements, network="HNLT", variants=("F2", "F3"), agents=(HP,), style=style),
        "market/component_balance",
        network="HNLT",
        agents=[HP],
        variants=["F2", "F3"],
    )
    export(
        plot_cumulative_balance(
            base.settlements,
            network=("HNHT", "HNLT"),
            variants=tuple(LABELS),
            cohorts=("selected_consumer",),
            style=style,
        ),
        "market/cumulative_consumer_balance",
        networks=["HNHT", "HNLT"],
        cohort="selected_consumer",
        variants=list(LABELS),
    )
    export(plot_component_dispatch(data.dispatch, variant="F2", style=style), "physical/dispatch", variant="F2")
    export(
        plot_component_power(data.powers, variants=("F2",), style=style),
        "physical/thermal_power",
        variant="F2",
        signal="thermal",
    )
    for name, components in (
        ("hnht_power", ("CHP1System", "CHP2System", BOILER, "VSIStorageSystem")),
        ("coupling_hnlt_power", (HP, "HeatExchanger1System", "HVFAStorageSystem", "OuterCapillaryTubeMatsSystem")),
    ):
        export(
            plot_component_power(data.powers, variants=("F2",), components=components, style=style),
            f"physical/{name}",
            components=components,
            variant="F2",
        )
    for network in ("HNHT", "HNLT"):
        export(
            plot_network_temperatures(
                data.temperatures,
                network=network,
                variant="F2",
                style=style,
                initialization_window_s=(0, 540) if network == "HNHT" else None,
            ),
            f"network/temperatures_{network}",
            network=network,
            variant="F2",
        )
    export(
        plot_chain_collapse(data.collapse, variants=("F2", "F3"), style=style),
        "actions/collapse",
        variants=["F2", "F3"],
        separate_cohort_denominators=True,
    )
    export(
        plot_transfer_relations(
            base.actions, component=HP, variants=("F2", "F3"), annotate_fixed_setpoint=True, style=style
        ),
        "actions/hp_transfer",
        variants=["F2", "F3"],
        requested="REPLAYED",
        no_causal_fit=True,
    )
    export(
        plot_transfer_relations(
            base.boiler_actions, component=BOILER, variants=("C0_F2", "C1_F2"), allocation_period_s=900, style=style
        ),
        "actions/boiler_transfer",
        variants=["C0_F2", "C1_F2"],
        requested="recorded",
        no_causal_fit=True,
    )
    export(
        plot_transfer_relations(
            base.boiler_periods,
            component=BOILER,
            variants=("C0_F2", "C1_F2"),
            relations=(("requested_kwh", "delivered_kwh"),),
            style=style,
        ),
        "actions/boiler_energy_transfer",
        variants=["C0_F2", "C1_F2"],
        period_s=900,
        no_causal_fit=True,
    )
    report = (
        "# Coupled market/dispatch visualization V2.1\n\nOffline only; no simulation or controller execution.\n\n"
        "Issue-time quantities are full products; delivery slots already distribute all products once.\n"
        "Dispatch uses recorded status/loading, not a proof of physical transfer. "
        "Power is signed native kW with explicit meter sides.\n"
        "Temperature requirements/errors follow the existing evaluator. "
        "Collapse cohorts retain their separate denominators and REPLAYED request origin.\n"
        "C0/C1 is a separate adapter intervention. Relations are observations, not causal fits.\n\n"
        "## Scientific review\n\n" + json.dumps(metadata["scientific_review"], indent=2) + "\n\n"
        "## Validation\n\n"
        + json.dumps({k: v for k, v in data.checks.items() if k != "forecast_counts"}, indent=2)
        + "\n\n## Figures\n\n"
        + "\n".join(f"- [{e['name']}]({e['files'][0]})" for e in exporter.manifest["figures"])
        + "\n\n## Missing capabilities\n\n"
        + "\n".join(f"- {value}" for value in missing)
        + "\n"
    )
    return exporter.finish(report)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-root", type=Path, default=Path(__file__).resolve().parents[2] / "results")
    parser.add_argument("--recipe-id", default="coupled-scientific-v1")
    parser.add_argument("--window-start-hour", type=float)
    parser.add_argument("--window-end-hour", type=float)
    parser.add_argument("--recipe-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--input-mode", choices=("auto", "cohort", "single-run"), default="auto")
    parser.add_argument("--run-name", help="Native run prefix or episode stem; ambiguity is never resolved arbitrarily")
    args = parser.parse_args()
    path = generate_report(
        args.results_root,
        recipe_id=args.recipe_id,
        window_s=(
            (args.window_start_hour if args.window_start_hour is not None else 0) * 3600,
            (args.window_end_hour if args.window_end_hour is not None else 12) * 3600,
        )
        if args.window_start_hour is not None or args.window_end_hour is not None
        else None,
        recipe_version=args.recipe_version,
        input_mode=args.input_mode,
        run_name=args.run_name,
    )
    print(path)  # noqa: T201 -- explicit offline CLI result path


if __name__ == "__main__":
    main()
