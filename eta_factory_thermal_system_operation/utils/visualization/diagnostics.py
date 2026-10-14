"""Recorded/replayed collapse cohorts and non-causal transfer relations."""

import numpy as np

from .style import (
    COLORS,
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


def plot_chain_collapse(view, *, variants, cohorts=None, subjects=None, split_subjects=False, style=DEFAULT_STYLE):
    data = select(view.frame, variant=variants, cohort=cohorts, subject=subjects)
    groups = list(data.groupby(["cohort", "subject"] if split_subjects else "cohort", sort=True))
    stage_colors = {stage: COLORS[i % len(COLORS)] for i, stage in enumerate(sorted(view.frame.first_stage.unique()))}
    with publication_style():
        figure, axes = make_figure(max(1, len(groups)), sharex=False)
        for (cohort, group), axis in zip(groups, axes, strict=False):
            names = sorted(group.variant.unique())
            stages = sorted(group.first_stage.unique())
            denominators = np.array([len(group[group.variant == name]) for name in names])
            bottom = np.zeros(len(names))
            for stage in stages:
                counts = [len(group[(group.variant == name) & (group.first_stage == stage)]) for name in names]
                percentages = np.asarray(counts) * 100 / denominators
                axis.bar(
                    range(len(names)), percentages, bottom=bottom, label=display_label(stage), color=stage_colors[stage]
                )
                bottom += percentages
            axis.set_xticks(range(len(names)), [provider_label(name, style) for name in names])
            axis.set_ylim(0, 105)
            totals = ", ".join(
                f"{provider_label(name, style)}: n={int(count)}"
                for name, count in zip(names, denominators, strict=True)
            )
            cohort_label = (
                " / ".join(display_label(c) for c in cohort) if isinstance(cohort, tuple) else display_label(cohort)
            )
            axis.set_title(f"{cohort_label}: separate denominator ({totals})", fontsize=9)
            finish_axis(axis, "Share [%]")
        if not groups:
            axes[0].text(0.5, 0.5, "No collapse evidence", transform=axes[0].transAxes, ha="center")
        axes[-1].set_xlabel("Compared against saved baseline; component requests are offline REPLAYED")
        finish_figure(figure)
        return figure


def plot_transfer_relations(  # noqa: PLR0912 -- independently validated evidence stages and scientific annotations
    view,
    *,
    component,
    variants,
    relations=None,
    allocation_period_s=None,
    annotate_fixed_setpoint=False,
    style=DEFAULT_STYLE,
):
    relations = relations or (
        ("allocated_sell_kwh", "requested_power_kw"),
        ("requested_power_kw", "written_temperature_c"),
        ("written_temperature_c", "physical_heat_kw"),
    )
    data = select(view.frame, component=component, variant=variants)
    with publication_style():
        figure, axes = make_figure(len(relations), sharex=False)
        energy_relation = tuple(relations) == (("requested_kwh", "delivered_kwh"),)
        if energy_relation:
            figure.set_size_inches(5, 4.5)
        for (x, y), axis in zip(relations, axes, strict=True):
            for column in (x, y):
                if column not in view.specs:
                    raise ValueError(f"Transfer requires declared quantity metadata: {column}")
                expected = {
                    "allocated_sell_kwh": ("kWh", "DERIVED", "interval_energy"),
                    "requested_power_kw": ("kW", "REQUESTED", "power"),
                    "written_temperature_c": ("degC", "WRITTEN", "temperature"),
                    "written_temperature_k": ("K", "WRITTEN", "temperature"),
                    "selected_temperature_c": ("degC", "SELECTED", "temperature"),
                    "selected_temperature_k": ("K", "SELECTED", "temperature"),
                    "physical_heat_kw": ("kW", "PHYSICAL", "power"),
                    "requested_kwh": ("kWh", "REQUESTED", "interval_energy"),
                    "delivered_kwh": ("kWh", "PHYSICAL", "interval_energy"),
                }.get(column)
                if expected is None:
                    raise ValueError(f"Unsupported transfer quantity: {column}")
                require_spec(view, column, expected[0], expected[1], kind=expected[2])
            for variant, label, color in variant_identity(data, style):
                group = data[data.variant == variant]
                modes = group.groupby("status", dropna=False) if "status" in group else [(None, group)]
                for mode, points in modes:
                    pairs = points[[x, y]].notna().all(axis=1)
                    marker = (
                        "x"
                        if mode is not None and "clipped" in str(mode)
                        else "s"
                        if mode == "fallback"
                        else "v"
                        if mode == "off"
                        else "."
                    )
                    mode_label = f"{label}: {display_label(mode)}" if mode is not None else label
                    axis.scatter(
                        points.loc[pairs, x],
                        points.loc[pairs, y],
                        color=color,
                        label=mode_label,
                        marker=marker,
                        s=14,
                        alpha=0.45,
                    )
            if data.empty or not data[[x, y]].notna().all(axis=1).any():
                axis.text(0.5, 0.5, "Stage-paired evidence unavailable", transform=axis.transAxes, ha="center")
            labels = {
                "allocated_sell_kwh": "Allocated SELL",
                "requested_power_kw": "Requested\npower",
                "written_temperature_c": "Written\nsetpoint",
                "written_temperature_k": "Written\nsetpoint",
                "selected_temperature_c": "Selected\nsetpoint",
                "selected_temperature_k": "Selected\nsetpoint",
                "physical_heat_kw": "Physical\nheat",
                "requested_kwh": "Requested energy",
                "delivered_kwh": "Delivered energy",
            }
            axis.set_xlabel(f"{labels[x].replace(chr(10), ' ')} [{view.specs[x].unit}]")
            finish_axis(axis, f"{labels[y]} [{view.specs[y].unit}]")
            _transfer_boundaries(axis, data, x, y, view.specs[x].unit)
            _transfer_references(axis, data, x, y, allocation_period_s, annotate_fixed_setpoint)
        notes = []
        for column in ("request_origin", "transfer_flags"):
            if column in data:
                notes.extend(str(value) for value in data[column].dropna().unique())
        if "status" in data:
            notes.append("Recorded modes: x = clipped, square = fallback")
        axes[0].set_title(
            "A - Market allocation to requested power"
            if len(relations) == 3
            else "Requested vs delivered interval energy"
            if energy_relation
            else "Stage-paired transfer",
            fontsize=9,
        )
        if len(relations) == 3:
            axes[1].set_title("B - Requested power to written temperature", fontsize=9)
            axes[2].set_title(
                "C - Written temperature to physical heat"
                + (f"; {data.heat_meter_side.iloc[0]}" if "heat_meter_side" in data and not data.empty else ""),
                fontsize=9,
            )
        notes.insert(0, f"{display_label(component)}: paired observations, not causal attribution")
        if annotate_fixed_setpoint:
            notes.insert(0, "Quantity information at fixed-temperature mapping")
        if notes:
            figure.suptitle("\n".join(notes), fontsize=8)
        finish_figure(figure)
        return figure


def _transfer_references(axis, data, x, y, allocation_period_s, annotate_fixed_setpoint):
    """Draw contracts and observed constants only, never fitted relationships."""
    if x == "requested_kwh" and y == "delivered_kwh" and not data.empty:
        pairs = data[[x, y]].dropna()
        if not pairs.empty:
            low = min(0.0, pairs.min().min())
            high = max(1e-9, pairs.max().max()) * 1.05
            axis.plot(
                [low, high], [low, high], "--", color="black", linewidth=0.8, label="1:1 request/delivery reference"
            )
            axis.set_xlim(low, high)
            axis.set_ylim(low, high)
            axis.set_aspect("equal", adjustable="box")
    if x == "allocated_sell_kwh" and y == "requested_power_kw" and allocation_period_s is not None:
        pairs = data[[x, y]].dropna()
        if allocation_period_s <= 0:
            raise ValueError("Allocation-period reference requires a positive duration")
        factor = 3600 / allocation_period_s
        if not np.allclose(pairs[y], pairs[x] * factor, atol=1e-9, rtol=1e-12):
            raise ValueError("Allocation-period reference does not match saved requests")
        upper = max(float(pairs[x].max()), 1e-9) if not pairs.empty else 1
        axis.plot(
            [0, upper],
            [0, upper * factor],
            "--",
            color="black",
            linewidth=0.8,
            label=f"{allocation_period_s:g} s conversion reference (not fitted)",
        )
    if annotate_fixed_setpoint and y == "written_temperature_c":
        values = data[y].dropna().unique()
        if len(values) != 1:
            raise ValueError("Fixed-setpoint annotation requires one saved finite written temperature")
        axis.annotate(
            f"Fixed adapter setpoint: {values[0]:g} degC", (0.99, 0.1), xycoords="axes fraction", ha="right", fontsize=8
        )


def _transfer_boundaries(axis, data, x, y, unit):
    if y == "physical_heat_kw" and "heat_meter_side" in data:
        sides = data.heat_meter_side.dropna().unique()
        if len(sides) != 1:
            raise ValueError("Transfer physical heat requires one declared meter side")
        axis.set_title(sides[0], fontsize=8)
    if x == "allocated_sell_kwh" and "allocation_network" in data:
        networks = data.allocation_network.dropna().unique()
        if len(networks) != 1:
            raise ValueError("Transfer allocation requires one declared SELL market")
        axis.set_xlabel(f"Allocated SELL [{unit}], {networks[0]}")
