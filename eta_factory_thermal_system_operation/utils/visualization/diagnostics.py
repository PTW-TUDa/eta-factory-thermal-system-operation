"""Recorded/replayed collapse cohorts and non-causal transfer relations."""

import numpy as np

from .style import COLORS, DEFAULT_STYLE, finish_axis, finish_figure, make_figure, publication_style, variant_identity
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
            bottom = np.zeros(len(names))
            for stage in stages:
                counts = [len(group[(group.variant == name) & (group.first_stage == stage)]) for name in names]
                axis.bar(range(len(names)), counts, bottom=bottom, label=stage, color=stage_colors[stage])
                bottom += counts
            axis.set_xticks(range(len(names)), names)
            totals = ", ".join(f"{name}: n={int(count)}" for name, count in zip(names, bottom, strict=True))
            cohort_label = " / ".join(cohort) if isinstance(cohort, tuple) else cohort
            axis.set_title(f"{cohort_label}: separate denominator ({totals})", fontsize=9)
            finish_axis(axis, "First-collapse count")
        if not groups:
            axes[0].text(0.5, 0.5, "No collapse evidence", transform=axes[0].transAxes, ha="center")
        axes[-1].set_xlabel("Compared against saved baseline; component requests are offline REPLAYED")
        finish_figure(figure)
        return figure


def plot_transfer_relations(view, *, component, variants, relations=None, style=DEFAULT_STYLE):
    relations = relations or (
        ("allocated_sell_kwh", "requested_power_kw"),
        ("requested_power_kw", "written_temperature_c"),
        ("written_temperature_c", "physical_heat_kw"),
    )
    data = select(view.frame, component=component, variant=variants)
    with publication_style():
        figure, axes = make_figure(len(relations), sharex=False)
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
                    marker = "x" if mode is not None and "clipped" in str(mode) else "s" if mode == "fallback" else "."
                    mode_label = f"{label}: {mode}" if mode is not None else label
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
        notes = []
        for column in ("request_origin", "transfer_flags"):
            if column in data:
                notes.extend(str(value) for value in data[column].dropna().unique())
        if "status" in data:
            notes.append("Recorded modes: x = clipped, square = fallback")
        axes[0].set_title(f"{component}: paired observations, not causal attribution", fontsize=10)
        if notes:
            figure.suptitle("; ".join(notes), fontsize=8, wrap=True)
        finish_figure(figure)
        return figure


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
