"""Saved-data diagnostic plots; dashed references are model criteria, not safety certificates."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_safety_analysis import (
    HP_P,
    HP_Q,
    PERMISSION,
)


def save_plots(run, tables, output, peak_s) -> None:  # noqa: PLR0915
    e = run.episode

    def finish(fig, name):
        for ax in fig.axes:
            ax.grid(alpha=0.2)
            ax.set_xlabel("Synthetic elapsed time [h]")
        fig.savefig(output / f"{name}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(3, 1, figsize=(13, 8), sharex=True, layout="constrained")
    x = e.index / 3600
    axes[0].plot(x, e.HNLT_localState_fMidTemperature, label="HNLT middle")
    axes[0].plot(x, e.HNLT_localState_fUpperTemperature, label="HNLT upper", alpha=0.7)
    axes[0].set_ylabel("Temperature [degC]")
    axes[1].step(x, e[PERMISSION], where="post", label="HNLT model permission")
    axes[1].step(x, e.diagnostic_HP_internal_bAlgorithmPermission, where="post", linestyle="--", label="HP permission")
    axes[1].set_ylabel("Permission [0/1]")
    for name, label in (
        ("HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm", "Applied MBC ON"),
        ("diagnostic_HP_internal_top_selectControlMode_bSetStatusOn", "HP selected ON"),
    ):
        axes[2].step(x, e[name], where="post", label=label, linewidth=0.8)
    axes[2].set_ylabel("Command [0/1]")
    for ax in axes:
        for row in tables["authorization_episodes"].itertuples():
            ax.axvspan(row.first_flagged_s / 3600, row.sample_window_end_s / 3600, color="red", alpha=0.09)
        ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8)
    fig.suptitle("Saved weekly authorization losses; shaded windows use 180-s sample convention")
    finish(fig, "01_authorization_timeline")

    fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True, layout="constrained")
    local = e.loc[peak_s - 7200 : peak_s + 3600]
    x = local.index / 3600
    for layer in ("Upper", "Mid", "Lower"):
        axes[0].plot(x, local[f"HNLT_localState_f{layer}Temperature"], label=layer)
    axes[0].axhline(55, linestyle="--", color="black", label="Nominal nonproduction middle-node upper reference")
    axes[0].set_ylabel("Temperature [degC]")
    for name, label in (
        ("HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate", "HEX into HNLT"),
        ("HNLT_OuterCapillaryTubeMats_WMZ235_sensorState_fHeatFlowRate", "OCTM withdrawal positive"),
        (HP_Q, "HP hot-side signed meter"),
    ):
        axes[1].plot(x, local[name], label=label)
    axes[1].set_ylabel("Power [kW]")
    for name, label in (
        (PERMISSION, "HNLT permission"),
        ("bProductionModeActivated", "Production"),
        ("bHeatingModeActivated", "Heating mode"),
    ):
        axes[2].step(x, local[name], where="post", label=label)
    axes[2].set_ylabel("Flag [0/1]")
    for ax in axes:
        ax.axvline(peak_s / 3600, color="red", linestyle=":")
        ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1))
    fig.suptitle("HNLT maximum: preceding trajectory and saved physical response")
    finish(fig, "02_hnlt_peak")

    fig, axes = plt.subplots(3, 1, figsize=(13, 8), sharex=True, layout="constrained")
    axes[0].plot(e.index / 3600, e[HP_Q], label="Hot-side signed heat meter")
    axes[0].plot(e.index / 3600, e[HP_P], label="Electric input")
    axes[0].set_ylabel("Power [kW]")
    axes[1].plot(e.index / 3600, e.diagnostic_HP_internal_conditionCheck_T1 - 273.15, label="T1 source inlet")
    axes[1].axhline(50, linestyle="--", color="red", label="Recorded T1 maximum")
    axes[1].set_ylabel("Temperature [degC]")
    hp = tables["hp_periods"]
    axes[2].plot(hp.end_s / 3600, hp.book_clipping_residual_kwh, label="Book clipping residual, NOT physical residual")
    axes[2].set_ylabel("Energy [kWh / 15 min]")
    for ax in axes:
        ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8)
    fig.suptitle("HP evidence: independent cold-side heat is not measured in these artifacts")
    finish(fig, "03_hp_energy_boundaries")

    first = tables["authorization_episodes"].iloc[0]
    local = e.loc[max(first.first_flagged_s - 1800, 0) : first.sample_window_end_s + 1800]
    fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True, layout="constrained")
    x = local.index / 3600
    axes[0].plot(x, local.HNLT_localState_fMidTemperature, marker=".", label="HNLT mid")
    axes[0].set_ylabel("Temperature [degC]")
    for name, label in (
        (PERMISSION, "Permission"),
        ("HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm", "Applied MBC ON"),
        ("diagnostic_HP_internal_top_selectControlMode_bSetStatusOn", "Selected HP ON"),
    ):
        axes[1].step(x, local[name], where="post", label=label)
    axes[1].set_ylabel("Flag [0/1]")
    axes[2].plot(x, local[HP_Q], marker=".", label="HP hot-side signed heat")
    axes[2].plot(x, local[HP_P], marker=".", label="HP electricity")
    axes[2].set_ylabel("Power [kW]")
    for ax in axes:
        ax.axvspan(first.first_flagged_s / 3600, first.sample_window_end_s / 3600, color="red", alpha=0.09)
        ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1))
    fig.suptitle("First recorded authorization-loss episode; sampled timing only")
    finish(fig, "04_first_authorization_loss")
