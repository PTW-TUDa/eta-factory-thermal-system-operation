"""Stage-separated decision chains and interval request/delivery figures."""

from .style import (
    DEFAULT_STYLE,
    display_label,
    finish_axis,
    finish_figure,
    make_figure,
    publication_style,
    variant_identity,
    window_series,
)
from .validation import require_spec, select


def _missing_panel(axis, stage):
    if not axis.lines:
        axis.text(0.5, 0.5, f"{stage} evidence unavailable", transform=axis.transAxes, ha="center", fontsize=8)


def _action_panel(axis, view, data, column, unit, stage, label, style, *, window=None):
    has_evidence = column in data and data[column].notna().any()
    if has_evidence:
        require_spec(view, column, unit, stage)
        for name, variant_label, color in variant_identity(data, style):
            group = data[data.variant == name]
            phase = "endpoint_s" if stage in {"PHYSICAL", "SELECTED", "WRITTEN"} else "time_s"
            axis.plot(group[phase] / 3600, group[column], label=variant_label, color=color, linewidth=1)
    else:
        axis.text(0.5, 0.5, f"{stage} evidence unavailable", transform=axis.transAxes, ha="center", fontsize=8)
    finish_axis(axis, f"{label} [{unit}]")
    if window:
        axis.set_xlim(window[0] / 3600, window[1] / 3600)


def _action_panels(axes, view, data, style, window):
    panels = (
        ("requested_power_kw", "kW", "REQUESTED", "Requested power"),
        ("written_temperature_c", "degC", "WRITTEN", "Written T"),
        ("selected_temperature_c", "degC", "SELECTED", "Selected T"),
        ("physical_heat_kw", "kW", "PHYSICAL", "Physical heat"),
        ("physical_status", "1", "PHYSICAL", "Observed\ncomponent/system status"),
    )
    for axis, panel in zip(axes, panels, strict=True):
        _action_panel(axis, view, data, *panel, style, window=window)
    if "hp_off_sentinel" in data and data.hp_off_sentinel.any():
        axes[1].set_title("0 K OFF sentinel omitted from temperature view; native values retained", fontsize=8)
    for index, column in ((2, "selected_setpoint_scope"), (3, "heat_meter_side")):
        if column in data and len(labels := data[column].dropna().unique()) == 1:
            axes[index].set_title(labels[0], fontsize=8)
    if not data.empty and "request_origin" in data and data.request_origin.eq("REPLAYED").any():
        axes[0].set_title("REQUESTED power: offline replay, not recorded telemetry", fontsize=9)


def plot_bid_to_action_timeline(  # noqa: PLR0913 -- explicit independent view/filter inputs
    actions,
    *,
    component,
    network,
    agent,
    forecasts=None,
    clearing=None,
    settlements=None,
    duration_s,
    lead_s,
    variants=None,
    window_s=None,
    style=DEFAULT_STYLE,
):
    data = select(actions.frame, component=component, variant=variants)
    with publication_style():
        figure, axes = make_figure(9)
        if forecasts is not None:
            forecast = select(
                forecasts.frame, network=network, agent=agent, duration_s=duration_s, lead_s=lead_s, variant=variants
            )
            require_spec(forecasts, "prediction_kw", "kW")
            require_spec(forecasts, "actual_kw", "kW")
            for name, label, color in variant_identity(forecast, style):
                window_series(axes[0], forecast[forecast.variant == name], "prediction_kw", label, color)
            if not forecast.empty:
                window_series(
                    axes[0],
                    forecast[forecast.variant == sorted(forecast.variant.unique())[0]],
                    "actual_kw",
                    "Actual target mean",
                    "black",
                )
        finish_axis(axes[0], "Signed forecast [kW]")
        _missing_panel(axes[0], "Forecast")
        for index, column, label in (
            (1, "bid_buy_kwh", "Submitted BUY"),
            (2, "cleared_buy_kwh", "Cleared BUY\nproduct"),
        ):
            if clearing is not None:
                trades = select(
                    clearing.frame, network=network, agent=agent, duration_s=duration_s, lead_s=lead_s, variant=variants
                )
                require_spec(clearing, column, "kWh")
                for name, variant_label, color in variant_identity(trades, style):
                    group = trades[trades.variant == name]
                    axes[index].step(
                        (group.issue_s + group.lead_s) / 3600,
                        group[column],
                        where="post",
                        label=variant_label,
                        color=color,
                    )
            finish_axis(axes[index], f"{label} [kWh]")
            _missing_panel(axes[index], label)
        if settlements is not None:
            balance = select(settlements.frame, network=network, agent=agent, variant=variants)
            require_spec(settlements, "balance_kwh", "kWh")
            for name, label, color in variant_identity(balance, style):
                window_series(axes[3], balance[balance.variant == name], "balance_kwh", label, color)
        finish_axis(axes[3], "Consumer signed\nbalance [kWh]")
        _missing_panel(axes[3], "Settlement")
        _action_panels(axes[4:], actions, data, style, window_s)
        axes[0].set_title(
            f"{network}: {display_label(agent)} / {display_label(component)}\n"
            "Network/delivery-period association only; no bilateral matching",
            fontsize=10,
        )
        axes[-1].set_xlabel("Evaluation time [h, UTC]; commands at t, response at t + sampling time")
        if window_s:
            axes[-1].set_xlim(window_s[0] / 3600, window_s[1] / 3600)
        finish_figure(figure)
        return figure


def plot_component_mechanism(actions, *, component, variants=None, window_s=None, style=DEFAULT_STYLE):
    data = select(actions.frame, component=component, variant=variants)
    with publication_style():
        figure, axes = make_figure(6)
        if "allocated_sell_kwh" in data:
            require_spec(actions, "allocated_sell_kwh", "kWh")
            for name, label, color in variant_identity(data, style):
                group = data[data.variant == name]
                axes[0].step(group.time_s / 3600, group.allocated_sell_kwh, where="post", label=label, color=color)
        finish_axis(axes[0], "Allocated SELL slot [kWh]")
        _missing_panel(axes[0], "Allocation")
        _action_panels(axes[1:], actions, data, style, window_s)
        axes[0].set_title(f"{display_label(component)}: allocation to physical response")
        axes[-1].set_xlabel("Evaluation time [h, UTC]; response sampled at interval endpoint")
        finish_figure(figure)
        return figure


def plot_requested_vs_delivered(view, *, component, variants=None, style=DEFAULT_STYLE):
    require_spec(view, "requested_kwh", "kWh", "REQUESTED", kind="interval_energy")
    require_spec(view, "delivered_kwh", "kWh", "PHYSICAL", kind="interval_energy")
    data = select(view.frame, component=component, variant=variants)
    with publication_style():
        figure, axes = make_figure(3)
        for name, label, color in variant_identity(data, style):
            group = data[data.variant == name].copy()
            x = group.end_s / 3600
            axes[0].plot(x, group.requested_kwh, color=color, linestyle="--", label=f"{label}: requested")
            axes[0].plot(x, group.delivered_kwh, color=color, label=f"{label}: delivered")
            axes[1].plot(x, (group.delivered_kwh - group.requested_kwh).abs(), color=color)
            axes[2].plot(x, group.requested_kwh.cumsum(), color=color, linestyle="--", label=f"{label}: requested")
            axes[2].plot(x, group.delivered_kwh.cumsum(), color=color, label=f"{label}: delivered")
        for axis, label in zip(
            axes, ("Interval energy [kWh]", "Absolute error [kWh]", "Cumulative energy [kWh]"), strict=True
        ):
            finish_axis(axis, label)
        axes[0].set_title(f"{display_label(component)}: interval request vs delivered energy (not exact tracking)")
        axes[-1].set_xlabel("Delivery period end [h from evaluation start, UTC]")
        finish_figure(figure)
        return figure
