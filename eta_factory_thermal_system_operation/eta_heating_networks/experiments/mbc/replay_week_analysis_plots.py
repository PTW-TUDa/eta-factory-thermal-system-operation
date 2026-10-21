"""Diagnostic figures from saved weekly samples only; no smoothing or resimulation."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_analysis import JOINS


def save_plots(run, output) -> None:  # noqa: PLR0912, PLR0915
    e = run.episode
    hours = e.index / 3600
    colors = ("#277da8", "#d24e37", "#319360")

    def finish(figure, name, *, joins=True, xlabel="Synthetic elapsed time [h]"):
        for axis in figure.axes:
            axis.grid(alpha=0.2)
            if joins:
                for hour in range(24, 168, 24):
                    axis.axvline(hour, color="0.5", linestyle=":", linewidth=0.8)
                axis.set_xlim(0, 168)
            axis.set_xlabel(xlabel)
        figure.savefig(output / f"{name}.png", dpi=160, bbox_inches="tight")
        plt.close(figure)

    figure, axes = plt.subplots(2, 1, figsize=(13, 7), layout="constrained", sharex=True)
    for network, axis in zip(("HNHT", "HNLT"), axes, strict=True):
        for layer, color in zip(("Upper", "Mid", "Lower"), colors, strict=True):
            axis.plot(hours, e[f"{network}_localState_f{layer}Temperature"], label=layer, color=color, linewidth=1)
        production = e.bProductionModeActivated.ge(0.5)
        low = np.where(production, 45 if network == "HNHT" else 10, 40 if network == "HNHT" else 25)
        high = np.where(production, 85 if network == "HNHT" else 50, 85 if network == "HNHT" else 55)
        axis.step(hours, high, where="post", linestyle="--", color="0.25", label="Model permission limits (mid node)")
        axis.step(hours, low, where="post", linestyle="--", color="0.25")
        denied = e[f"Strategy_localState_bAlgorithmPermission_{network}"].eq(0)
        axis.scatter(
            hours[denied],
            e.loc[denied, f"{network}_localState_fMidTemperature"],
            color="red",
            s=5,
            label="Permission = 0",
        )
        axis.set_title(f"{network}: stored physical temperature trajectory")
        axis.set_ylabel("Temperature [degC]")
        axis.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8)
    finish(figure, "01_network_temperatures")

    figure, axes = plt.subplots(2, 1, figsize=(13, 7), layout="constrained", sharex=True)
    for axis, prefix, band, label in (
        (axes[0], "HNHT_VSIStorageSystem_VSIStorage_localState", (60, 70), "VSI"),
        (axes[1], "HNLT_HVFASystem_localStorageState", (25, 40), "HVFA"),
    ):
        for layer, color in zip(("Upper", "Mid", "Lower"), colors, strict=True):
            axis.plot(hours, e[f"{prefix}_f{layer}Temperature"], label=layer, color=color, linewidth=1)
        mean = (e[f"{prefix}_fUpperTemperature"] + e[f"{prefix}_fLowerTemperature"]) / 2
        axis.plot(hours, mean, color="black", linewidth=0.8, label="Upper/lower mean (SOC input)")
        axis.axhspan(*band, color="green", alpha=0.08, label="Preferred mean SOC band, not safety limit")
        axis.set_title(label)
        axis.set_ylabel("Temperature [degC]")
        axis.legend(loc="upper left", fontsize=8, ncol=2)
    finish(figure, "02_storage_states")

    figure, axes = plt.subplots(3, 1, figsize=(13, 9), layout="constrained", sharex=True)
    axes[0].plot(hours, e.diagnostic_HP_internal_conditionCheck_T1 - 273.15, label="T1 source inlet")
    axes[0].axhline(50, color="red", linestyle="--", label="Recorded T1 maximum = 50 degC")
    axes[0].set_ylabel("Temperature [degC]")
    for name, label in (
        ("HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm", "MBC ON"),
        ("diagnostic_HP_internal_top_selectControlMode_bSetStatusOn", "Selected ON"),
        ("diagnostic_HP_internal_bAlgorithmPermission", "Permission"),
    ):
        axes[1].step(hours, e[name], where="post", label=label, linewidth=0.9)
    axes[1].set_ylabel("Boolean command/status")
    axes[2].plot(hours, e.HNHT_HNLT_HeatPump1System_P_el, label="Electric power")
    axes[2].plot(hours, e.HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate, label="Signed hot-side meter")
    axes[2].set_ylabel("Power [kW]")
    for axis in axes:
        axis.legend(fontsize=9, loc="upper right")
    figure.suptitle("HP: selection, temperature protection and physical response")
    finish(figure, "03_hp_interlocks")

    figure, axes = plt.subplots(2, 3, figsize=(14, 7), layout="constrained")
    days = run.report["source_days_utc"]
    for join, axis, index in zip(JOINS, axes.flat, range(6), strict=True):
        local = e.loc[join - 1800 : join + 1800]
        for network, color in zip(("HNHT", "HNLT"), colors, strict=False):
            axis.plot(
                (local.index - join) / 60,
                local[f"{network}_localState_fMidTemperature"],
                marker=".",
                label=f"{network} mid",
                color=color,
            )
        axis.axvline(0, color="black", linestyle=":")
        axis.set_title(f"{join / 3600:.0f} h: {days[index]} ->\n{days[index + 1]}", fontsize=10)
        axis.set_ylabel("Temperature [degC]")
        axis.legend(fontsize=8)
    finish(figure, "04_all_six_joins", joins=False, xlabel="Minutes relative to historical day join")
    figure, axes = plt.subplots(2, 1, figsize=(12, 7), layout="constrained")
    for axis, end in zip(axes, (1800, 7200), strict=True):
        local = e.loc[:end]
        for network in ("HNHT", "HNLT"):
            axis.plot(
                local.index / 3600,
                local[f"{network}_localState_fMidTemperature"],
                marker=".",
                label=f"{network} mid",
            )
        axis.set_ylabel("Temperature [degC]")
        axis.set_title(f"Initialization to {end / 3600:g} h (raw temperatures, no backfilled error)")
        axis.legend()
    finish(figure, "05_initial_transient", joins=False)

    figure, axes = plt.subplots(3, 1, figsize=(13, 9), layout="constrained", sharex=True)
    groups = (
        (
            "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate",
            "HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate",
        ),
        (
            "HNLT_OuterCapillaryTubeMats_WMZ235_sensorState_fHeatFlowRate",
            "HNLT_HVFASystem_WMZ7x0_sensorState_fHeatFlowRate",
            "HNLT_HVFASystem_WMZx05_sensorState_fHeatFlowRate",
        ),
        (
            "fHeatFlowRate_StaticHeating",
            "fHeatFlowRate_UnderfloorHeating",
            "fHeatFlowRate_InnerCapillaryTubeMats",
            "fHeatFlowRate_Compressor",
        ),
    )
    for axis, group in zip(axes, groups, strict=True):
        for name in group:
            axis.plot(hours, e[name], linewidth=0.8, label=name.replace("_sensorState_fHeatFlowRate", ""))
        axis.set_ylabel("Signed raw power [kW]")
        axis.legend(fontsize=7, loc="upper right")
    finish(figure, "06_thermal_flows")

    market = run.traces["market"]
    figure, axes = plt.subplots(2, 1, figsize=(13, 7), layout="constrained", sharex=True)
    for network, axis in zip(("HNHT", "HNLT"), axes, strict=True):
        settled = market.loc[market.market_id.eq(network) & market.settlement_status.eq("completed")]
        consumers = [
            agent["name"]
            for agent in run.config["agents"]
            if agent["type"] == "consumer" and network in agent["config"]["base_config"]["connections_markets"]
        ]
        columns = [f"settled_balancing_energy_{agent}" for agent in consumers]
        consumer_gross = settled[columns].abs().sum(axis=1)
        total_gross = settled.settled_balancing_positive - settled.settled_balancing_negative
        axis.plot(settled.settlement_end_s / 3600, total_gross, label="All billed components: gross")
        axis.plot(settled.settlement_end_s / 3600, consumer_gross, label="Forecast consumers only: gross")
        axis.set_title(f"{network}: completed settlement intervals (not unmet thermal demand)")
        axis.set_ylabel("Balancing / 15 min [kWh]")
        axis.legend()
    finish(figure, "07_balancing")

    worst = int(e.HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate.idxmin())
    local = e.loc[worst - 1800 : worst + 1800]
    x = local.index / 3600
    figure, axes = plt.subplots(3, 1, figsize=(12, 8), layout="constrained", sharex=True)
    for name, label in (
        ("HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm", "MBC ON"),
        ("diagnostic_HP_internal_top_selectControlMode_bSetStatusOn", "Selected ON"),
        ("diagnostic_HP_internal_bAlgorithmPermission", "Permission"),
    ):
        axes[0].step(x, local[name], where="post", label=label)
    axes[0].set_ylabel("Boolean")
    axes[1].plot(x, local.diagnostic_HP_internal_conditionCheck_T1 - 273.15, marker=".", label="T1 inlet")
    limit = e.diagnostic_HP_internal_conditionCheck_T1_max.iloc[0] - 273.15
    axes[1].axhline(limit, color="red", linestyle="--", label="Recorded T1 maximum")
    axes[1].set_ylabel("Temperature [degC]")
    for name, label in (
        ("HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate", "Signed hot-side heat meter"),
        ("HNHT_HNLT_HeatPump1System_P_el", "Electric power"),
    ):
        axes[2].plot(x, local[name], marker=".", label=label)
    axes[2].set_ylabel("Power [kW]")
    for axis in axes:
        axis.axvline(worst / 3600, color="black", linestyle=":")
        axis.legend(fontsize=8)
    figure.suptitle("Saved samples around the largest HP hot-side reverse-flow reading")
    finish(figure, "08_hp_reverse_flow_detail", joins=False)
