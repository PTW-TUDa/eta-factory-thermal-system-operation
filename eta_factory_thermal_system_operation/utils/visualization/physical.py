"""Categorical dispatch, meter powers and temperature evidence without simulation."""

from matplotlib.patches import Patch

from .style import (
    DEFAULT_STYLE,
    display_label,
    finish_axis,
    finish_figure,
    make_figure,
    provider_label,
    publication_style,
    variant_identity,
)
from .validation import require_spec, select

STATE_COLORS = {
    "off": "#eeeeee",
    "on": "#009E73",
    "system on": "#56B4E9",
    "loading": "#D55E00",
    "discharging": "#0072B2",
    "unknown": "#999999",
}


def plot_component_dispatch(view, *, variant, components=None, style=DEFAULT_STYLE):
    data = select(view.frame, variant=variant, component=components)
    names = list(components) if components is not None else sorted(data.component.unique())
    with publication_style():
        figure, axes = make_figure(1)
        figure.set_size_inches(11, max(3.5, len(names) * 0.45 + 1.5))
        axis = axes[0]
        for index, component in enumerate(names):
            group = data[data.component == component]
            for state, color in STATE_COLORS.items():
                intervals = [
                    (row.time_s / 3600, (row.endpoint_s - row.time_s) / 3600)
                    for row in group[group.state == state].itertuples()
                ]
                if intervals:
                    axis.broken_barh(intervals, (index - 0.4, 0.8), facecolors=color, edgecolors="none")
            if group.empty:
                axis.text(0, index, "State evidence unavailable", fontsize=7)
        evidence_labels = []
        for component in names:
            evidence = data[data.component == component].state_evidence.dropna().unique()
            kind = "recorded status"
            if not len(evidence):
                kind = "unknown evidence"
            elif any("bLoading" in item for item in evidence):
                kind = "storage direction"
            elif all(item.endswith("CHP_bStatusOn") for item in evidence):
                kind = "physical CHP status"
            elif all(item == "diagnostic_HP_internal_physical_bStatusOn" for item in evidence):
                kind = "physical compressor status"
            elif all("controlState_bStatusOn" in item for item in evidence):
                kind = "system status"
            evidence_labels.append(f"{display_label(component)} - {kind}")
        axis.set_yticks(range(len(names)), evidence_labels, fontsize=7)
        axis.set_ylim(-0.6, max(0.6, len(names) - 0.4))
        axis.invert_yaxis()
        axis.set_title(f"{provider_label(variant, style)}: categorical recorded dispatch")
        axis.set_xlabel("Control interval [h]; system ON is not proof of heat transfer")
        axis.grid(axis="x", alpha=0.2)
        used = [state for state in STATE_COLORS if state in set(data.state)]
        figure.legend(
            [Patch(facecolor=STATE_COLORS[s]) for s in used], used, loc="outside lower center", ncol=3, fontsize=7
        )
        return figure


def plot_component_power(view, *, variants, components=None, signals=("thermal",), style=DEFAULT_STYLE):
    require_spec(view, "value_kw", "kW", kind="power")
    data = select(view.frame, variant=variants, component=components, signal=signals)
    facets = list(data.groupby(["component", "network", "signal"], sort=True))
    with publication_style():
        figure, axes = make_figure(max(1, len(facets)), sharex=True)
        for (identity, group), axis in zip(facets, axes, strict=False):
            if group.side.nunique() != 1:
                raise ValueError("One power facet must have one declared physical side")
            for variant, label, color in variant_identity(group, style):
                values = group[group.variant == variant]
                axis.plot(values.endpoint_s / 3600, values.value_kw, color=color, label=label, linewidth=1)
            axis.set_title(
                f"{display_label(identity[0])} / {identity[1]} / {identity[2]}: {group.side.iloc[0]}", fontsize=8
            )
            axis.axhline(0, color="black", linewidth=0.6)
            finish_axis(axis, "Native power [kW]")
            if group.value_kw.isna().all():
                axis.text(0.5, 0.5, "Power evidence unavailable", transform=axis.transAxes, ha="center")
        if not facets:
            axes[0].text(0.5, 0.5, "Power evidence unavailable", transform=axes[0].transAxes, ha="center")
        axes[-1].set_xlabel("Physical interval endpoint [h]; signed native meter values")
        finish_figure(figure)
        return figure


def _temperature_data(view, network, variants):
    if not network:
        raise ValueError("Temperature network must be explicit")
    for column in ("upper_c", "middle_c", "lower_c", "heating_target_c", "cooling_target_c"):
        require_spec(view, column, "degC", kind="temperature")
    for column in ("heating_error_k", "cooling_error_k"):
        require_spec(view, column, "K", kind="temperature_error")
    return select(view.frame, network=network, variant=variants)


def _temperature_errors(axes, data, style):
    for variant, label, color in variant_identity(data, style):
        group = data[data.variant == variant]
        for column, line in (("heating_error_k", "-"), ("cooling_error_k", "--")):
            if group[column].notna().any():
                _mode_series(axes, group, column, color, f"{label}: {column.split('_')[0]} error", line)
    axes.axhline(0, color="black", linewidth=0.6)
    finish_axis(axes, "One-sided error [K]")


def _mode_series(axis, data, column, color, label, line="-"):
    """Emphasize active HNLT modes in display only; retain both evaluator arrays."""
    if data.network.eq("HNLT").all() and column.startswith(("heating_", "cooling_")):
        heating = column.startswith("heating_")
        active = data.heating_mode.eq(1 if heating else 0)
        for mask, suffix, alpha, linestyle in ((active, "active", 1, "-"), (~active, "inactive", 0.3, "--")):
            if data[column].where(mask).notna().any():
                axis.plot(
                    data.endpoint_s / 3600,
                    data[column].where(mask),
                    color=color,
                    alpha=alpha,
                    linestyle=linestyle,
                    label=f"{label} ({suffix})",
                )
    else:
        axis.plot(data.endpoint_s / 3600, data[column], color=color, label=label, linestyle=line)


def plot_network_temperatures(view, *, network, variant, initialization_window_s=None, style=DEFAULT_STYLE):
    data = _temperature_data(view, network, variant)
    with publication_style():
        figure, axes = make_figure(3)
        for column, label, color, line in (
            ("upper_c", "Upper", "#D55E00", "-"),
            ("middle_c", "Middle", "#009E73", "-"),
            ("lower_c", "Lower", "#0072B2", "-"),
            ("heating_target_c", "Heating requirement", "#444444", "--"),
            ("cooling_target_c", "Cooling requirement", "#CC79A7", "--"),
        ):
            if data[column].notna().any():
                _mode_series(axes[0], data, column, color, label, line)
        finish_axis(axes[0], "Temperature [degC]")
        _temperature_errors(axes[1], data, style)
        for column, label, line in (
            ("production_mode", "Production mode", "-"),
            ("heating_mode", "Heating mode", "--"),
        ):
            require_spec(view, column, "1", kind="boolean")
            axes[2].step(data.endpoint_s / 3600, data[column], where="post", label=label, linestyle=line)
        finish_axis(axes[2], "Recorded mode [1]")
        axes[2].set_yticks([0, 1])
        axes[0].set_title(f"{network} - {provider_label(variant, style)}: levels and existing evaluator requirements")
        if initialization_window_s is not None:
            for axis in axes[:2]:
                axis.axvspan(
                    initialization_window_s[0] / 3600, initialization_window_s[1] / 3600, color="#888888", alpha=0.15
                )
            axes[1].text(
                0.01, 0.85, "Initialization transient retained in KPIs", transform=axes[1].transAxes, fontsize=7
            )
        axes[-1].set_xlabel("Physical endpoint [h]; reset excluded")
        finish_figure(figure)
        return figure


def plot_temperature_error(view, *, network, variants, style=DEFAULT_STYLE):
    data = _temperature_data(view, network, variants)
    with publication_style():
        figure, axes = make_figure(1)
        _temperature_errors(axes[0], data, style)
        axes[0].set_title(f"{network}: existing one-sided evaluator deviations, not a new KPI")
        axes[0].set_xlabel("Physical endpoint [h]")
        finish_figure(figure)
        return figure
