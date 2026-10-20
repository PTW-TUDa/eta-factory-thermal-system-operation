"""Diagnostic plots of existing physical traces; no resampling or controller execution."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis import (
    BOUNDARY_S,
    INPUT_SIGNALS,
    WIDE_WINDOW,
    WINDOW,
    SavedRun,
    temperatures,
    window,
)

SOURCE_LABEL = "Source change: 2025-02-11 -> 2025-09-08 (UTC)"


def annotate(axis, *, zoom: bool = False) -> None:
    axis.axvline(BOUNDARY_S / 3600, color="black", linestyle="--", linewidth=1)
    axis.set_xlabel("Elapsed physical simulation time [h]")
    axis.grid(alpha=0.2)
    if zoom:
        axis.set_xlim(WIDE_WINDOW[0] / 3600, WIDE_WINDOW[1] / 3600)


def finish(figure, output: Path, name: str) -> None:
    figure.suptitle(SOURCE_LABEL, fontsize=10)
    figure.tight_layout()
    figure.savefig(output / f"{name}.png", dpi=170)
    plt.close(figure)


def save_plots(run: SavedRun, output: Path) -> None:
    thermal = temperatures(run.episode)
    for network in ("HNHT", "HNLT"):
        figure, axis = plt.subplots(figsize=(10, 3.5))
        for layer in ("Upper", "Mid", "Lower"):
            key = f"{network}_localState_f{layer}Temperature"
            axis.plot(thermal.index / 3600, thermal[key], label=layer, linewidth=1.2)
        axis.set_ylabel(f"{network} buffer temperature [degC]")
        annotate(axis)
        axis.legend(ncol=3)
        finish(figure, output, f"{network.lower()}_full")
    figure, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    for axis, network in zip(axes, ("HNHT", "HNLT"), strict=True):
        for layer in ("Upper", "Mid", "Lower"):
            key = f"{network}_localState_f{layer}Temperature"
            selected = window(thermal, WIDE_WINDOW)
            axis.plot(selected.index / 3600, selected[key], marker=".", label=layer)
        axis.set_ylabel(f"{network} [degC]")
        annotate(axis, zoom=True)
        axis.legend(ncol=3)
    finish(figure, output, "networks_join")
    figure, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    for axis, network in zip(axes, ("HNHT", "HNLT"), strict=True):
        selected = window(thermal, WINDOW)
        for layer in ("Upper", "Mid", "Lower"):
            key = f"{network}_localState_f{layer}Temperature"
            axis.plot(selected.index / 3600, selected[key], marker=".", label=layer)
        axis.set_ylabel(f"{network} [degC]")
        annotate(axis)
        axis.set_xlim(WINDOW[0] / 3600, WINDOW[1] / 3600)
        axis.legend(ncol=3)
    finish(figure, output, "networks_boundary_20min")
    save_input_plot(run, output)
    save_action_plot(run, output)
    save_forecast_plot(run, output)


def save_input_plot(run: SavedRun, output: Path) -> None:
    inputs = window(run.traces["inputs"].set_index("time_s"), WIDE_WINDOW)
    figure, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    for agent, signal in INPUT_SIGNALS.items():
        axes[0].step(inputs.index / 3600, inputs[signal], where="post", label=agent.removesuffix("System"))
    axes[0].set_ylabel("Signed exogenous power [kW]")
    axes[0].legend(ncol=3, fontsize=8)
    axes[1].step(inputs.index / 3600, inputs.t_amb, where="post", color="tab:red")
    axes[1].set_ylabel("Ambient [degC]")
    for key, label in (("bproductionmodeactivated", "Production"), ("bheatingmodeactivated", "Heating")):
        axes[2].step(inputs.index / 3600, inputs[key], where="post", label=label)
    axes[2].set_ylabel("Mode [0/1]")
    axes[2].legend()
    for axis in axes:
        annotate(axis, zoom=True)
    finish(figure, output, "inputs_and_modes_join")


def save_action_plot(run: SavedRun, output: Path) -> None:
    actions = window(run.actions, WIDE_WINDOW)
    figure, axes = plt.subplots(3, 1, figsize=(11, 9), sharex=True)
    status_labels = []
    for name in actions:
        if "bSetStatus" in name:
            axis = axes[0]
        elif "HeatPump" in name:
            axis = axes[2]
        elif "fSetPoint" in name:
            axis = axes[1]
        else:
            continue
        label = name.removeprefix("HNHT_HNLT_").removeprefix("HNHT_").removeprefix("HNLT_")
        label = label.split("_")[0].removesuffix("System")
        offset = 1.4 * len(status_labels) if axis is axes[0] else 0
        if axis is axes[0]:
            status_labels.append(label)
        axis.step(actions.index / 3600, actions[name] + offset, where="post", label=label)
    for axis, unit in zip(axes, ("ON request [0/1]", "Setpoint [degC; 0=OFF]", "HP setpoint [K; 0=OFF]"), strict=True):
        axis.set_ylabel(unit)
        annotate(axis, zoom=True)
        if axis is not axes[0]:
            axis.legend(ncol=3, fontsize=8, loc="upper right")
    axes[0].set_yticks([1.4 * i + 0.5 for i in range(len(status_labels))], status_labels, fontsize=8)
    axes[0].set_ylabel("ON requests [0/1 per row]")
    finish(figure, output, "actions_join")


def save_forecast_plot(run: SavedRun, output: Path) -> None:
    inputs = window(run.traces["inputs"].set_index("time_s"), WIDE_WINDOW)
    forecasts = run.forecasts
    figure, axes = plt.subplots(3, 2, figsize=(12, 9), sharex=True)
    for axis, (agent, signal) in zip(axes.flat, INPUT_SIGNALS.items(), strict=True):
        selected = forecasts.loc[
            (forecasts.agent == agent)
            & (forecasts.forecast_target_end_s - forecasts.forecast_target_start_s == 900)
            & (forecasts.forecast_target_start_s == forecasts.forecast_issued_at_s)
        ]
        selected = window(selected.set_index("forecast_issued_at_s"), WIDE_WINDOW)
        axis.step(inputs.index / 3600, inputs[signal], where="post", label="Applied exogenous input (180-s hold)")
        # A forecast interval is not an interpolated line between successive issuance points.
        for i, row in enumerate(selected.itertuples()):
            end = min(row.forecast_target_end_s, float(run.report["simulated_duration_s"]))
            axis.hlines(
                row.forecast_point_kw,
                row.Index / 3600,
                end / 3600,
                color="tab:orange",
                linewidth=2,
                label="900-s Persistence target" if i == 0 else None,
            )
        axis.set_title(agent.removesuffix("System"), fontsize=10)
        axis.set_ylabel("Signed power [kW]")
        annotate(axis, zoom=True)
        axis.legend(fontsize=6)
    finish(figure, output, "persistence_and_applied_loads_join")
