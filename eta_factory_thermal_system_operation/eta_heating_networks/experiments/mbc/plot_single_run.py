"""Capability-based normal-run recipe using the existing shared V1/V2 renderers."""

from dataclasses import asdict
from pathlib import Path

from eta_factory_thermal_system_operation.utils.visualization.artifacts import ArtifactExporter, data_hash
from eta_factory_thermal_system_operation.utils.visualization.comparison import plot_kpi_comparison
from eta_factory_thermal_system_operation.utils.visualization.contracts import PlotStyle
from eta_factory_thermal_system_operation.utils.visualization.forecast import (
    plot_forecast_horizon_heatmap,
    plot_forecast_timeline,
)
from eta_factory_thermal_system_operation.utils.visualization.market import (
    plot_agent_allocation,
    plot_agent_bids,
    plot_allocation_stack,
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


def generate_single_report(data, *, recipe_id, window_s, supplied_root: Path, plotting_code: dict):
    variant = data.context.variant
    window = window_s or (0, data.duration_s)
    if not 0 <= window[0] < window[1] <= data.duration_s:
        raise ValueError(f"Single-run window must be within recorded duration {data.duration_s / 3600:g} h")
    style = PlotStyle({variant: "Saved coupled MBC run"}, {variant: "#0072B2"})
    views = data.views
    metadata = {
        "recipe_version": 2,
        "recipe_id": recipe_id,
        "input_mode": "single-run",
        "supplied_results_root": str(supplied_root.resolve()),
        "selected_native_run_directory": str(data.run_directory.resolve()),
        "native_provenance": data.provenance,
        "plotting_code": plotting_code,
        "run_contexts": [asdict(data.context)],
        "selected_time_window_s": list(window),
        "window_rule": (
            "Display window for issue/delivery/physical time axes; KPIs and scores use complete saved evidence"
        ),
        "capabilities": sorted(
            name for name, view in views.items() if not view.frame.empty and name not in data.missing
        ),
        "missing_capabilities": data.missing,
        "skipped_figures": [],
        "signal_specs": {name: {key: asdict(spec) for key, spec in view.specs.items()} for name, view in views.items()},
        "plot_data_hashes": {name: data_hash(view) for name, view in views.items()},
        "evidence_origin": "Only selected native run files; no historical cohort, controller replay or live connection",
        "clock_rule": "Reset excluded, physical row i+1 paired with interval i; legacy hour is not a join key",
    }
    exporter = ArtifactExporter(data.run_directory / "plots" / recipe_id, metadata=metadata, sources=data.sources)

    def skip(name, reason):
        exporter.manifest["skipped_figures"].append({"name": name, "reason": reason})

    def export(figure, name, *, time_axis=True, **details):
        if time_axis:
            for axis in figure.axes:
                axis.set_xlim(window[0] / 3600, window[1] / 3600)
                for line in axis.lines:
                    if len(line.get_xdata()) == 1:
                        line.set_marker(".")
                        line.set_markersize(4)
        exporter.export(figure, name, details={"variant": variant, "display_window_s": list(window)} | details)

    _plot_market(data, export, skip, style, window)
    _plot_physical(data, export, skip, style)
    _plot_kpis(data, export, skip, style)
    _plot_forecasts(data, export, skip, style)
    for name, capability in (
        ("actions/collapse", "collapse"),
        ("actions/replayed_transfer", "transfer"),
        ("actions/boiler_C0_C1", "boiler_mechanism_comparison"),
        ("comparison/providers", "cross_provider_comparison"),
    ):
        skip(name, data.missing[capability])
    report = (
        "# Native coupled MBC single-run visualization\n\n"
        f"Series: {data.context.experiment_id}; run: {variant}; duration: {data.duration_s / 3600:g} h.\n"
        "Only native files in the selected run directory are read; no historical cohort fallback.\n"
        "REQUESTED/replay and paired comparison evidence is not synthesized.\n"
        "Forecast truth is saved post-hoc scenario-window information and may extend beyond physical simulation.\n"
        f"Topology: {data.provenance['topology_source']}.\n"
        f"Completed settlement counts: {data.provenance['settlement_counts']}.\n\n"
        "## Generated figures\n\n"
        + "\n".join(f"- [{entry['name']}]({entry['files'][0]})" for entry in exporter.manifest["figures"])
        + "\n\n## Skipped figures\n\n"
        + "\n".join(f"- {entry['name']}: {entry['reason']}" for entry in exporter.manifest["skipped_figures"])
        + "\n"
    )
    return exporter.finish(report)


def _plot_market(data, export, skip, style, window):
    views, variant = data.views, data.context.variant
    if "clearing" in views and not views["clearing"].frame.empty:
        clearing = views["clearing"]
        for network, rows in clearing.frame.groupby("network", sort=True):
            products = sorted(set(zip(rows.duration_s, rows.lead_s, strict=True)))
            duration, lead = (900, 0) if (900, 0) in products else products[0]
            export(
                plot_market_timeline(
                    clearing, network=network, variant=variant, duration_s=duration, lead_s=lead, style=style
                ),
                f"market/timeline_{network}",
                network=network,
                duration_s=duration,
                lead_s=lead,
                time_view="issue",
            )
            consumers = [name for name in data.provenance["selected_consumers"] if name in set(rows.agent)]
            consumers = consumers or list(sorted(rows.agent.unique())[:2])
            export(
                plot_agent_bids(
                    clearing,
                    network=network,
                    variant=variant,
                    agents=consumers,
                    duration_s=duration,
                    lead_s=lead,
                    style=style,
                ),
                f"market/agent_bids_{network}",
                network=network,
                agents=consumers,
                duration_s=duration,
                lead_s=lead,
            )
            export(
                plot_market_products(
                    clearing, network=network, variants=(variant,), time_view="issue", products=products, style=style
                ),
                f"market/products_{network}",
                network=network,
                products_s=products,
                time_view="issue",
            )
    else:
        skip("market/timelines_bids_products", data.missing.get("market", "No saved clearing events"))
    if "settlements" in views and not views["settlements"].frame.empty:
        settlement = views["settlements"]
        export(plot_market_balance(settlement, style=style), "market/cohort_balance", time_axis=False)
        for network, rows in settlement.frame.groupby("network", sort=True):
            agents = [name for name in data.provenance["selected_consumers"] if name in set(rows.agent)]
            agents = agents or list(sorted(rows.agent.unique())[:2])
            export(
                plot_agent_allocation(settlement, network=network, variant=variant, agents=agents, style=style),
                f"market/allocations_{network}",
                network=network,
                agents=agents,
                time_view="delivery",
            )
            for side in ("buy", "sell"):
                export(
                    plot_allocation_stack(
                        settlement, network=network, variant=variant, side=side, window_s=window, style=style
                    ),
                    f"market/stack_{side}_{network}",
                    network=network,
                    side=side,
                    time_view="delivery",
                )
            export(
                plot_cumulative_balance(
                    settlement, network=network, variants=(variant,), cohorts=("selected_consumer",), style=style
                ),
                f"market/cumulative_consumer_{network}",
                network=network,
                cohort="selected_consumer",
            )
    else:
        skip("market/allocations_balancing", data.missing.get("market", "No completed settlement evidence saved"))


def _plot_physical(data, export, skip, style):
    views, variant = data.views, data.context.variant
    if views["dispatch"].frame.state.ne("unknown").any():
        export(plot_component_dispatch(views["dispatch"], variant=variant, style=style), "physical/dispatch")
    else:
        skip("physical/dispatch", "No recorded component status/loading evidence")
    if views["powers"].frame.value_kw.notna().any():
        export(plot_component_power(views["powers"], variants=(variant,), style=style), "physical/thermal_power")
    else:
        skip("physical/thermal_power", "No native component heat-meter columns saved")
    if "temperatures" in views:
        temperature = views["temperatures"]
        for network, rows in temperature.frame.groupby("network", sort=True):
            if rows[["upper_c", "middle_c", "lower_c"]].notna().any().any():
                export(
                    plot_network_temperatures(temperature, network=network, variant=variant, style=style),
                    f"network/temperatures_{network}",
                    network=network,
                )
            else:
                skip(f"network/temperatures_{network}", "Network temperature levels not saved")
    else:
        skip("network/temperatures", data.missing["temperatures"])


def _plot_kpis(data, export, skip, style):
    views, variant = data.views, data.context.variant
    if "kpis" in views and not views["kpis"].frame.empty:
        preferred = (
            "costs/costs_total",
            "CO2_emissions/CO2_emissions_sum",
            "energy_efficiency/energy_gas_consumption",
            "energy_efficiency/energy_electrical_consumption",
            "security_of_supply/hnht_rmse",
            "security_of_supply/hnlt_heating_rmse",
        )
        metrics = [metric for metric in preferred if metric in set(views["kpis"].frame.metric)]
        metrics = metrics or list(views["kpis"].frame.metric.unique()[:6])
        export(
            plot_kpi_comparison(views["kpis"], metrics=metrics, variants=(variant,), style=style),
            "kpis/official",
            time_axis=False,
            metrics=metrics,
            comparison="single run, no comparative claim",
        )
    else:
        skip("kpis/official", data.missing.get("kpis", "Evaluation JSON contains no official metric leaves"))


def _plot_forecasts(data, export, skip, style):
    views = data.views
    if "forecast" in views:
        forecast = views["forecast"]
        groups = forecast.frame.groupby(["network", "agent", "duration_s", "lead_s"], sort=True)
        network, agent, duration, lead = next(iter(groups))[0]
        if "forecast_scores" in views:
            scored = views["forecast_scores"].frame
            selected = scored[scored.agent.isin(data.provenance["selected_consumers"])]
            selected = selected if not selected.empty else scored
            network, agent, duration, lead = next(
                iter(selected.groupby(["network", "agent", "duration_s", "lead_s"], sort=True))
            )[0]
        export(
            plot_forecast_timeline(
                forecast, network=network, agent=agent, duration_s=duration, lead_s=lead, style=style
            ),
            "forecast/timeline",
            time_axis=False,
            network=network,
            agent=agent,
            duration_s=duration,
            lead_s=lead,
            truth="Saved post-hoc scenario means, not inferred from physical episode",
        )
    else:
        skip("forecast/timeline", data.missing["forecast"])
    if "forecast_scores" in views:
        export(
            plot_forecast_horizon_heatmap(views["forecast_scores"], style=style),
            "forecast/horizons_mae_kw",
            time_axis=False,
            scored_rows=len(views["forecast_scores"].frame),
            incomplete_pairs_omitted=True,
        )
    else:
        skip("forecast/horizons_mae_kw", data.missing["forecast_scores"])
