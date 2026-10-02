import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import matplotlib

# Rendering in this module only writes files. The non-interactive backend avoids
# creating Tkinter GUI objects when ETA Ctrl evaluates policies inside a W&B
# sweep worker thread.
matplotlib.use("Agg")

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import gridspec
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D

SECONDS_PER_HOUR = 3600


class MetricRender:
    def __init__(self, path_results: Path) -> None:
        self.path_results = path_results

    def render_hnht_only_evaluation_metrics(self, save_name: Path, episode_evaluation_dict: dict):
        """
        Renders evaluation metrics as a PDF with formatted tables using GridSpec for precise spacing.
        """

        output_path = Path(self.path_results) / save_name

        with PdfPages(output_path) as pdf:
            n_tables = len(episode_evaluation_dict)
            fig = plt.figure(figsize=(8.27, 11.69))  # A4 portrait
            gs = gridspec.GridSpec(n_tables * 2, 1, height_ratios=[0.3, 1] * n_tables)
            gs.update(top=0.90, bottom=0.05, hspace=0.6)

            fig.text(
                0.5, 0.95, f"Results Name: {self.path_results.name}", ha="center", va="top", fontsize=8, style="italic"
            )

            for i, (table_title, metrics) in enumerate(episode_evaluation_dict.items()):
                # Title subplot
                ax_title = fig.add_subplot(gs[i * 2])
                ax_title.axis("off")
                ax_title.text(
                    0.5,
                    0.5,
                    table_title.replace("_", " ").capitalize(),
                    fontsize=11,
                    weight="bold",
                    ha="center",
                    va="center",
                )

                # Table subplot
                ax_table = fig.add_subplot(gs[i * 2 + 1])
                ax_table.axis("off")

                data = [
                    [k, f"{v['value']}" if v["value"] is not None and np.isfinite(v["value"]) else "N/A", v["unit"]]
                    for k, v in metrics.items()
                ]
                col_labels = ["Metric", "Value", "Unit"]

                table = ax_table.table(
                    cellText=data, colLabels=col_labels, loc="center", cellLoc="center", colWidths=[0.5, 0.25, 0.25]
                )

                # Style
                for _key, cell in table.get_celld().items():
                    cell.set_fontsize(10)
                    cell.set_height(0.2)

                for j in range(len(col_labels)):
                    cell = table[(0, j)]
                    cell.set_facecolor("#d3d3d3")
                    cell.get_text().set_weight("bold")

                last_row_idx = len(data)
                for j in range(len(col_labels)):
                    cell = table[(last_row_idx, j)]
                    cell.get_text().set_weight("bold")

            pdf.savefig(fig)
            plt.close(fig)


class Plotter:
    def __init__(
        self,
        path_results: Path,
        episode_df: pd.DataFrame,
        sampling_time: float,
        episode_duration: float,
        episode_datetime_begin: datetime,
    ) -> None:
        self.path_results = path_results
        self.episode_df = episode_df
        self.sampling_time = sampling_time
        self.episode_duration = episode_duration
        self.episode_datetime_begin = episode_datetime_begin

    _REWARD_AND_COST_COLUMNS = frozenset(
        {
            "electricity_costs",
            "remuneration_feed_in",
            "remuneration_self_consumption",
            "gas_costs",
            "temperature_costs",
            "switching_costs",
            "runtime_violation_costs",
            "maintenance_costs",
            "reward_total",
        }
    )

    @classmethod
    def _ensure_reward_cost_columns(cls, episode_df: pd.DataFrame) -> pd.DataFrame:
        """Fill missing reward/cost columns with zeros so plotting survives incomplete episode logs."""
        missing = [c for c in cls._REWARD_AND_COST_COLUMNS if c not in episode_df.columns]
        if not missing:
            return episode_df
        out = episode_df.copy()
        zeros = pd.Series(0.0, index=out.index, dtype=float)
        for col in missing:
            out[col] = zeros
        return out

    def render_hnht_only_sim_episode(self, save_name: Path):  # noqa: PLR0915
        # --- Setup Figure and Subplots ---
        fig, axes = plt.subplots(
            12,
            1,
            figsize=(14, 30),
            dpi=200,
            sharex=True,
            gridspec_kw={"height_ratios": [0.5, 0.5, 0.2, 0.5, 0.3, 0.7, 0.2, 0.5, 0.2, 0.5, 0.5, 0.5]},
        )
        plt.tight_layout()
        fig.subplots_adjust(left=0.1, bottom=0.05, right=0.85, top=0.95, wspace=0.2, hspace=0.05)

        # --- Prepare Data ---
        x = self.episode_df.index.to_numpy()
        y = self._ensure_reward_cost_columns(self.episode_df)
        dt_begin = self.episode_datetime_begin.replace(microsecond=0, second=0, minute=0)

        # --- Helper: Configure Time Ticks ---
        time_range = np.arange(
            (1 - self.episode_datetime_begin.minute / 60) * 3600 / self.sampling_time,
            self.episode_duration / self.sampling_time,
            3600 / self.sampling_time,
        )

        tick_positions, tick_labels = [], []
        for i in time_range:
            tick_date = dt_begin + timedelta(seconds=i * self.sampling_time)
            if tick_date.hour in [6, 12, 18]:
                tick_positions.append(i)
                tick_labels.append(tick_date.strftime("%H"))
            elif tick_date.hour == 0:
                tick_positions.append(i)
                tick_labels.append(tick_date.strftime("%d.%m.'%y"))

        # --- On/Off Heatmap ---
        ax = axes[0]
        actions = (
            y[
                [
                    "HNHT_CHP1System_CHP_bStatusOn",
                    "HNHT_CHP2System_CHP_bStatusOn",
                    "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_localState_bLoading",
                ]
            ]
            .astype(int)
            .transpose()
        )
        ax.imshow(actions, cmap="Reds", vmin=0, vmax=1, aspect="auto", interpolation="none")
        ax.set_yticks(np.arange(len(actions)))
        ax.set_yticklabels(["CHP1", "CHP2", "Boiler", "VSI On/Off", "VSI bLoading"], rotation=0, ha="right")
        ax.grid(which="minor", color="w", linestyle="-", linewidth=3)

        # get the rgb colors for the legend
        cmap = plt.get_cmap("Reds")
        norm = mcolors.Normalize(vmin=0, vmax=1)
        norm_y_0 = norm(0)
        norm_y_1 = norm(1)
        color_y_0 = cmap(norm_y_0)[:3]  # RGBA format
        color_y_1 = cmap(norm_y_1)[:3]  # RGBA format

        custom_lines = [Line2D([0], [0], color=color_y_0, lw=3), Line2D([0], [0], color=color_y_1, lw=3)]
        ax.legend(custom_lines, ["False", "True"], bbox_to_anchor=(1.0, 0.5), loc="center left", ncol=1)

        ax.set_title("On/Off")

        # --- operating points ---
        ax = axes[1]

        ax.plot(x, y["HNHT_CHP1System_setPointState_fOperatingPoint"], color="blue", label="CHP1")
        ax.plot(x, y["HNHT_CHP2System_setPointState_fOperatingPoint"], color="black", label="CHP2")
        ax.plot(x, y["HNHT_CondensingBoilerSystem_setPointState_fOperatingPoint"], color="red", label="Boiler")
        ax.plot(x, y["HNHT_VSIStorageSystem_setPointState_fOperatingPoint"], color="green", label="VSI")

        ax.set_ylabel("Operating Point [-]")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Operating Points")

        # --- Strategy Information ---

        ax = axes[2]
        ax.plot(x, y["Strategy_localState_bAlgorithmPermission_HNHT"], color="black", label="Algorithm Permission")
        ax.plot(x, y["bHeatingModeActivated"], color="darkgray", linestyle="dotted", label="bHeatingModeActivated")
        ax.plot(x, y["bProductionModeActivated"], color="grey", linestyle="--", label="bProductionModeActivated")
        ax.set_ylabel("True/False")
        ax.set_xticks(tick_positions)
        ax.set_ylim(-0.1, 1.1)  # Y-Achse auf den Bereich 0-1 beschränken
        ax.set_yticks([0, 1])  # Nur die Ticks 0 und 1 anzeigen
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Scenario Information")

        # --- Volume Flows Producer ---

        ax = axes[3]
        ax.plot(x, y["HNHT_CHP1System_WMZ32x_sensorState_fVolumeFlowRate"], color="red", label="CHP1")
        ax.plot(x, y["HNHT_CHP2System_WMZ32x_sensorState_fVolumeFlowRate"], color="orange", label="CHP2")
        ax.plot(x, y["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fVolumeFlowRate"], color="peru", label="Boiler")
        ax.plot(
            x, y["HNHT_VSIStorageSystem_WMZ305_sensorState_fVolumeFlowRate"], color="grey", linestyle="--", label="VSI"
        )

        ax.set_ylabel("Volume Flow in m^3/h")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Volume Flows")

        # --- Volume Flows Consumers ---
        ax = axes[4]
        ax.plot(x, y["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fVolumeFlowRate"], color="gray", label="CMH")
        ax.plot(x, y["VolumeFlow_CentralMachineHeating"], color="gray", linestyle="--", label="CMH - target")

        ax.plot(x, y["HNHT_StaticHeatingSystem_WMZ350_sensorState_fVolumeFlowRate"], color="darkgray", label="SH")
        ax.plot(x, y["VolumeFlow_StaticHeating"], color="darkgray", linestyle="--", label="SH - target")

        ax.plot(x, y["HNHT_HeatExchanger1System_WMZxxx_sensorState_fVolumeFlowRate"], color="black", label="HEX1")
        ax.plot(x, y["VolumeFlow_HeatExchanger1"], color="black", linestyle="--", label="HEX1 - target")

        ax.set_ylabel("Volume Flow in m^3/h")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Volume Flows")

        # --- HNHT Temperatures ---
        ax = axes[5]
        hnht_colors = [(192 / 255, 0, 0), (230 / 255, 125 / 255, 60 / 255)]
        ax.plot(x, y["HNHT_localState_fUpperTemperature"], color=hnht_colors[0], label="HNHT Buffer (upper)")
        ax.plot(
            x, y["HNHT_localState_fLowerTemperature"], color=hnht_colors[0], linestyle="--", label="HNHT Buffer (lower)"
        )
        ax.plot(
            x,
            y["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"],
            color=hnht_colors[1],
            label="VSI (upper)",
        )
        ax.plot(
            x,
            y["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"],
            color=hnht_colors[1],
            linestyle="--",
            label="VSI (lower)",
        )

        ax.set_ylabel("Temperature in °C")
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Storage Temperatures")

        # --- Temperature Metrics ---
        ax = axes[6]
        ax.plot(x, y["absolute_temperature_error"], color="black", label="Absolute Error")
        ax.set_ylabel("Error in K")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Temperature Metrics")

        # --- Energy Consumption ---
        ax = axes[7]
        ax.plot(x, y["hnht_electricity_consumption"], color=(1, 153 / 255, 51 / 255), label="Electricity Consumption")
        ax.plot(x, y["hnht_gas_consumption"], color=(153 / 255, 76 / 255, 0), label="Gas Consumption")
        ax.plot(
            x,
            y["eta_without_hnht_electric_power"],
            color="darkgray",
            linestyle="--",
            label="ETA-Factory Electricity Consumption",
        )
        ax.set_ylabel("Power in kW")
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Energy Consumption")

        # --- Energy Price ---
        ax = axes[8]
        ax.plot(x, y["price_electricity_00h"], color="black", label="El. Price")
        ax.set_ylabel("Price in €/kWh")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Energy Price")

        # --- Energy Costs ---
        ax = axes[9]
        ax.plot(x, y["electricity_costs"].cumsum(), color="black", label="Electricity Costs")
        ax.plot(x, y["remuneration_feed_in"].cumsum(), color="gray", linestyle="--", label="Remuneration Feed In")
        ax.plot(
            x,
            y["remuneration_self_consumption"].cumsum(),
            color="lightgray",
            linestyle="--",
            label="Remuneration Self Consumption",
        )
        ax.plot(x, y["gas_costs"].cumsum(), color="brown", label="Gas Costs")
        ax.set_ylabel("Costs in €")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Energy Costs")

        # --- Reward ---
        ax = axes[10]
        y["energy_costs"] = (
            y["electricity_costs"] + y["remuneration_feed_in"] + y["remuneration_self_consumption"] + y["gas_costs"]
        )
        ax.plot(x, y["energy_costs"].cumsum(), color="orange", label="Energy Costs")
        ax.plot(x, y["temperature_costs"].cumsum(), color="red", linestyle="--", label="Temperature Costs")
        ax.plot(x, y["switching_costs"].cumsum(), color="violet", linestyle="--", label="Switch Costs")
        ax.plot(
            x, y["runtime_violation_costs"].cumsum(), color="green", linestyle="--", label="Runtime Violation Costs"
        )
        ax.plot(x, y["maintenance_costs"].cumsum(), color="gray", linestyle="--", label="Maintenance Costs")
        ax.plot(x, y["reward_total"].cumsum(), color="black", label="Total Costs")
        ax.set_ylabel("Costs in €")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Rewards")

        # --- WMZ ---
        ax = axes[11]
        ax.plot(x, y["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate"], color="red", label="CMH")
        ax.plot(x, -y["fHeatFlowRate_CentralMachineHeating"], color="lightsalmon", linestyle="--", label="CMH - target")
        ax.plot(x, y["HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate"], color="black", label="SH")
        ax.plot(x, -y["fHeatFlowRate_StaticHeating"], color="lightgray", linestyle="--", label="SH - target")
        ax.plot(x, y["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"], color="green", label="HEX1")
        ax.plot(x, -y["fHeatFlowRate_HeatExchanger1"], color="mediumseagreen", linestyle="--", label="HEX1 - target")
        ax.set_ylabel("Thermal Load in kW")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax.set_title("Heat Meters")

        plt.tight_layout()
        plt.savefig(Path(self.path_results) / save_name)
        plt.close(fig)

    def render_hnht_only_live_episode(self, save_name: Path):  # noqa: PLR0915
        # --- Setup Figure and Subplots ---
        fig, axes = plt.subplots(
            10,
            1,
            figsize=(14, 30),
            dpi=200,
            sharex=True,
            gridspec_kw={"height_ratios": [0.5, 0.2, 0.5, 0.3, 0.7, 0.2, 0.5, 0.2, 0.5, 0.5]},
        )
        plt.tight_layout()
        fig.subplots_adjust(left=0.1, bottom=0.05, right=0.85, top=0.95, wspace=0.2, hspace=0.05)

        # --- Prepare Data ---
        x = self.episode_df.index.to_numpy()
        y = self._ensure_reward_cost_columns(self.episode_df)
        dt_begin_str = self.episode_df["time"].iloc[0]
        dt_begin = datetime.strptime(dt_begin_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)

        # --- Helper: Configure Time Ticks ---
        time_range = np.arange(
            (1 - dt_begin.minute / 60) * 3600 / self.sampling_time,
            self.episode_duration / self.sampling_time,
            3600 / self.sampling_time,
        )

        tick_positions, tick_labels = [], []
        for i in time_range:
            tick_date = dt_begin + timedelta(seconds=i * self.sampling_time)
            if tick_date.hour in [6, 12, 18]:
                tick_positions.append(i)
                tick_labels.append(tick_date.strftime("%H"))
            elif tick_date.hour == 0:
                tick_positions.append(i)
                tick_labels.append(tick_date.strftime("%d.%m.'%y"))

        # --- Actions Heatmap ---
        ax = axes[0]
        actions = (
            y[
                [
                    "HNHT_CHP1System_CHP_bStatusOn",
                    "HNHT_CHP2System_CHP_bStatusOn",
                    "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_localState_bLoading",
                ]
            ]
            .astype(int)
            .transpose()
        )
        ax.imshow(actions, cmap="Reds", vmin=0, vmax=1, aspect="auto", interpolation="none")
        ax.set_yticks(np.arange(len(actions)))
        ax.set_yticklabels(["CHP1", "CHP2", "Boiler", "VSI On/Off", "VSI bLoading"], rotation=0, ha="right")
        ax.grid(which="minor", color="w", linestyle="-", linewidth=3)

        # get the rgb colors for the legend
        cmap = plt.get_cmap("Reds")
        norm = mcolors.Normalize(vmin=0, vmax=1)
        norm_y_0 = norm(0)
        norm_y_1 = norm(1)
        color_y_0 = cmap(norm_y_0)[:3]  # RGBA format
        color_y_1 = cmap(norm_y_1)[:3]  # RGBA format

        custom_lines = [Line2D([0], [0], color=color_y_0, lw=3), Line2D([0], [0], color=color_y_1, lw=3)]
        ax.legend(custom_lines, ["False", "True"], bbox_to_anchor=(1.0, 0.5), loc="center left", ncol=1)

        # --- Strategy Information ---

        ax = axes[1]
        ax.plot(x, y["Strategy_localState_bAlgorithmPermission_HNHT"], color="black", label="Algorithm Permission")
        ax.plot(x, y["bHeatingModeActivated"], color="darkgray", linestyle="dotted", label="bHeatingModeActivated")
        ax.plot(x, y["bProductionModeActivated"], color="grey", linestyle="--", label="bProductionModeActivated")
        ax.set_ylabel("True/False")
        ax.set_xticks(tick_positions)
        ax.set_ylim(-0.1, 1.1)  # Y-Achse auf den Bereich 0-1 beschränken
        ax.set_yticks([0, 1])  # Nur die Ticks 0 und 1 anzeigen
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Volume Flows Producer ---

        ax = axes[2]
        ax.plot(x, y["HNHT_CHP1System_WMZ32x_sensorState_fVolumeFlowRate"], color="red", label="CHP1")
        ax.plot(x, y["HNHT_CHP2System_WMZ32x_sensorState_fVolumeFlowRate"], color="orange", label="CHP2")
        ax.plot(x, y["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fVolumeFlowRate"], color="peru", label="Boiler")
        ax.plot(
            x,
            (
                y["HNHT_VSIStorageSystem_PU305_localState_fVolumeFlowRate"]
                + y["HNHT_VSIStorageSystem_PU306_localState_fVolumeFlowRate"]
            ),
            color="grey",
            linestyle="--",
            label="VSI",
        )

        ax.set_ylabel("Volume Flow in m^3/h")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Volume Flows Consumers ---
        ax = axes[3]
        ax.plot(x, y["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fVolumeFlowRate"], color="gray", label="CMH")
        ax.plot(x, y["HNHT_StaticHeatingSystem_WMZ350_sensorState_fVolumeFlowRate"], color="darkgray", label="SH")
        ax.plot(x, y["HNHT_HeatExchanger1System_WMZxxx_sensorState_fVolumeFlowRate"], color="black", label="HEX1")

        ax.set_ylabel("Volume Flow in m^3/h")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- HNHT Temperatures ---
        ax = axes[4]
        hnht_colors = [(192 / 255, 0, 0), (230 / 255, 125 / 255, 60 / 255)]
        ax.plot(x, y["HNHT_localState_fUpperTemperature"], color=hnht_colors[0], label="HNHT Buffer (upper)")
        ax.plot(
            x, y["HNHT_localState_fLowerTemperature"], color=hnht_colors[0], linestyle="--", label="HNHT Buffer (lower)"
        )
        ax.plot(
            x,
            y["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"],
            color=hnht_colors[1],
            label="VSI (upper)",
        )
        ax.plot(
            x,
            y["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"],
            color=hnht_colors[1],
            linestyle="--",
            label="VSI (lower)",
        )

        ax.set_ylabel("Temperature in °C")
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Temperature Metrics ---
        ax = axes[5]
        ax.plot(x, y["absolute_temperature_error"], color="black", label="Absolute Error")
        ax.set_ylabel("Error in K")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- (3) Energy Consumption ---
        ax = axes[6]
        ax.plot(x, y["hnht_electricity_consumption"], color=(1, 153 / 255, 51 / 255), label="Electricity Consumption")
        ax.plot(x, y["hnht_gas_consumption"], color=(153 / 255, 76 / 255, 0), label="Gas Consumption")
        ax.plot(
            x,
            y["eta_without_hnht_electric_power"],
            color="darkgray",
            linestyle="--",
            label="ETA-Factory Electricity Consumption",
        )
        ax.set_ylabel("Power in kW")
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- (5) Energy Price ---
        ax = axes[7]
        ax.plot(x, y["price_electricity_00h"], color="black", label="El. Price")
        ax.set_ylabel("Price in €/kWh")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- (5) Reward ---
        ax = axes[8]
        ax.plot(x, y["electricity_costs"].cumsum(), color="orange", linestyle="--", label="Electricity Costs")
        ax.plot(x, y["gas_costs"].cumsum(), color="brown", linestyle="--", label="Gas Costs")
        ax.plot(x, y["temperature_costs"].cumsum(), color="red", linestyle="--", label="Temperature Costs")
        ax.plot(x, y["switching_costs"].cumsum(), color="violet", linestyle="--", label="Switch Costs")
        ax.plot(
            x, y["runtime_violation_costs"].cumsum(), color="green", linestyle="--", label="Runtime Violation Costs"
        )
        ax.plot(x, y["maintenance_costs"].cumsum(), color="gray", linestyle="--", label="Maintenance Costs")
        ax.plot(x, y["reward_total"].cumsum(), color="black", label="Total Costs")
        ax.set_ylabel("Costs in €")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- (6) WMZ ---
        ax = axes[9]
        ax.plot(x, y["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate"], color="red", label="CMH")
        ax.plot(x, y["HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate"], color="black", label="SH")
        ax.plot(x, y["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"], color="green", label="HEX1")
        ax.set_ylabel("Thermal Load in kW")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Save Figure ---

        plt.tight_layout()
        plt.savefig(Path(self.path_results) / save_name)
        plt.close(fig)

    def render_hnht_only_real2sim(  # noqa: PLR0915
        self,
        save_name: Path,
        real_scenario_path: Path,
    ):
        # --- Setup Figure and Subplots ---
        fig, axes = plt.subplots(
            14,
            1,
            figsize=(14, 35),
            dpi=200,
            sharex=True,
            gridspec_kw={"height_ratios": [0.5, 0.5, 0.2, 0.5, 0.5, 0.5, 0.7, 0.7, 0.5, 0.5, 0.5, 0.2, 0.5, 0.5]},
        )
        plt.tight_layout()
        fig.subplots_adjust(left=0.1, bottom=0.05, right=0.85, top=0.95, wspace=0.2, hspace=0.05)

        # --- Prepare Data ---
        df_real = pd.read_csv(real_scenario_path, sep=";", decimal=",")
        x = self.episode_df.index.to_numpy()
        y1 = self._ensure_reward_cost_columns(self.episode_df)
        y2 = self._ensure_reward_cost_columns(df_real)
        episode_datetime_begin = pd.to_datetime(df_real["time"][0])
        dt_begin = episode_datetime_begin.replace(microsecond=0, second=0, minute=0)

        # --- Helper: Configure Time Ticks ---
        episode_duration = len(df_real) * self.sampling_time
        time_range = np.arange(
            (1 - episode_datetime_begin.minute / 60) * 3600 / self.sampling_time,
            episode_duration / self.sampling_time,
            3600 / self.sampling_time,
        )

        tick_positions, tick_labels = [], []
        for i in time_range:
            tick_date = dt_begin + timedelta(seconds=i * self.sampling_time)
            if tick_date.hour in [6, 12, 18]:
                tick_positions.append(i)
                tick_labels.append(tick_date.strftime("%H"))
            elif tick_date.hour == 0:
                tick_positions.append(i)
                tick_labels.append(tick_date.strftime("%d.%m.'%y"))

        # --- Actions Heatmap ---
        ax = axes[0]
        actions = (
            y1[
                [
                    "HNHT_CHP1System_CHP_bStatusOn",
                    "HNHT_CHP2System_CHP_bStatusOn",
                    "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_localState_bLoading",
                ]
            ]
            .apply(pd.to_numeric, errors="coerce")
            .astype(int)
            .transpose()
        )
        ax.imshow(actions, cmap="Reds", vmin=0, vmax=1, aspect="auto", interpolation="none")
        ax.set_yticks(np.arange(len(actions)))
        ax.set_yticklabels(["CHP1", "CHP2", "Boiler", "VSI On/Off", "VSI bLoading"], rotation=0, ha="right")
        ax.grid(which="minor", color="w", linestyle="-", linewidth=3)

        # get the rgb colors for the legend
        cmap = plt.get_cmap("Reds")
        norm = mcolors.Normalize(vmin=0, vmax=1)
        norm_y_0 = norm(0)
        norm_y_1 = norm(1)
        color_y_0 = cmap(norm_y_0)[:3]  # RGBA format
        color_y_1 = cmap(norm_y_1)[:3]  # RGBA format

        custom_lines = [Line2D([0], [0], color=color_y_0, lw=3), Line2D([0], [0], color=color_y_1, lw=3)]
        ax.legend(custom_lines, ["False Sim", "True Sim"], bbox_to_anchor=(1.0, 0.5), loc="center left", ncol=1)

        ax = axes[1]
        actions = (
            y2[
                [
                    "HNHT_CHP1System_CHP_bStatusOn",
                    "HNHT_CHP2System_CHP_bStatusOn",
                    "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_localState_bLoading",
                ]
            ]
            .astype(int)
            .transpose()
        )
        ax.imshow(actions, cmap="Reds", vmin=0, vmax=1, aspect="auto", interpolation="none")
        ax.set_yticks(np.arange(len(actions)))
        ax.set_yticklabels(["CHP1", "CHP2", "Boiler", "VSI On/Off", "VSI bLoading"], rotation=0, ha="right")
        ax.grid(which="minor", color="w", linestyle="-", linewidth=3)

        # get the rgb colors for the legend
        cmap = plt.get_cmap("Reds")
        norm = mcolors.Normalize(vmin=0, vmax=1)
        norm_y_0 = norm(0)
        norm_y_1 = norm(1)
        color_y_0 = cmap(norm_y_0)[:3]  # RGBA format
        color_y_1 = cmap(norm_y_1)[:3]  # RGBA format

        custom_lines = [Line2D([0], [0], color=color_y_0, lw=3), Line2D([0], [0], color=color_y_1, lw=3)]
        ax.legend(custom_lines, ["False Real", "True Real"], bbox_to_anchor=(1.0, 0.5), loc="center left", ncol=1)

        # --- Strategy Information ---

        ax = axes[2]
        ax.plot(x, y2["Strategy_localState_bAlgorithmPermission_HNHT"], color="black", label="Algorithm Permission")
        ax.plot(x, y2["bHeatingModeActivated"], color="darkgray", linestyle="dotted", label="bHeatingModeActivated")
        ax.plot(x, y2["bProductionModeActivated"], color="grey", linestyle="--", label="bProductionModeActivated")
        ax.set_ylabel("True/False")
        ax.set_xticks(tick_positions)
        ax.set_ylim(-0.1, 1.1)  # Y-Achse auf den Bereich 0-1 beschränken
        ax.set_yticks([0, 1])  # Nur die Ticks 0 und 1 anzeigen
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Volume Flows Producer ---

        ax = axes[3]
        ax.plot(x, y1["HNHT_CHP1System_WMZ32x_sensorState_fVolumeFlowRate"], color="red", label="CHP1 sim")
        ax.plot(
            x,
            y2["HNHT_CHP1System_WMZ32x_sensorState_fVolumeFlowRate"],
            color="red",
            linestyle="dotted",
            label="CHP1 real",
        )
        ax.plot(x, y1["HNHT_CHP2System_WMZ32x_sensorState_fVolumeFlowRate"], color="orange", label="CHP2 sim")
        ax.plot(
            x,
            y2["HNHT_CHP2System_WMZ32x_sensorState_fVolumeFlowRate"],
            color="orange",
            linestyle="dotted",
            label="CHP2 real",
        )
        ax.plot(
            x, y1["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fVolumeFlowRate"], color="peru", label="Boiler sim"
        )
        ax.plot(
            x,
            y2["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fVolumeFlowRate"],
            color="peru",
            linestyle="dotted",
            label="Boiler real",
        )
        ax.set_ylabel("Volume Flow in m^3/h")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Volume Flows Storage ---

        ax.plot(x, y1["HNHT_VSIStorageSystem_WMZ305_sensorState_fVolumeFlowRate"], color="grey", label="VSI sim")
        ax.plot(
            x,
            (
                y2["HNHT_VSIStorageSystem_PU305_localState_fVolumeFlowRate"]
                + y2["HNHT_VSIStorageSystem_PU306_localState_fVolumeFlowRate"]
            ),
            color="grey",
            linestyle="dotted",
            label="VSI real",
        )
        ax.set_ylabel("Volume Flow in m^3/h")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Volume Flows Consumers ---
        ax = axes[5]
        ax.plot(
            x, y1["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fVolumeFlowRate"], color="gray", label="CMH sim"
        )
        ax.plot(
            x,
            y2["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fVolumeFlowRate"],
            color="gray",
            linestyle="dotted",
            label="CMH real",
        )
        ax.plot(x, y1["HNHT_StaticHeatingSystem_WMZ350_sensorState_fVolumeFlowRate"], color="darkgray", label="SH sim")
        ax.plot(
            x,
            y2["HNHT_StaticHeatingSystem_WMZ350_sensorState_fVolumeFlowRate"],
            color="darkgray",
            linestyle="dotted",
            label="SH real",
        )
        ax.plot(x, y1["HNHT_HeatExchanger1System_WMZxxx_sensorState_fVolumeFlowRate"], color="black", label="HEX1 sim")
        ax.plot(
            x,
            y2["HNHT_HeatExchanger1System_WMZxxx_sensorState_fVolumeFlowRate"],
            color="black",
            linestyle="dotted",
            label="HEX1 real",
        )

        ax.set_ylabel("Volume Flow in m^3/h")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- HNHT Buffer Temperatures ---
        ax = axes[6]
        hnht_colors = [
            (192 / 255, 0 / 255, 0 / 255),  # Dark red
            (211 / 255, 80 / 255, 25 / 255),  # Medium red-orange
            (230 / 255, 125 / 255, 60 / 255),  # Lighter orange
        ]
        ax.plot(x, y1["HNHT_localState_fUpperTemperature"], color=hnht_colors[0], label="HNHT Buffer (upper) sim")
        ax.plot(
            x,
            y2["HNHT_localState_fUpperTemperature"],
            color=hnht_colors[0],
            linestyle="dotted",
            label="HNHT Buffer (upper) real",
        )
        ax.plot(x, y1["HNHT_localState_fMidTemperature"], color=hnht_colors[1], label="HNHT Buffer (mid) sim")
        ax.plot(
            x,
            y2["HNHT_localState_fMidTemperature"],
            color=hnht_colors[1],
            linestyle="dotted",
            label="HNHT Buffer (mid) real",
        )
        ax.plot(x, y1["HNHT_localState_fLowerTemperature"], color=hnht_colors[2], label="HNHT Buffer (lower) sim")
        ax.plot(
            x,
            y2["HNHT_localState_fLowerTemperature"],
            color=hnht_colors[2],
            linestyle="dotted",
            label="HNHT Buffer (lower) real",
        )

        ax.set_ylabel("Temperature in °C")
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- VSI Temperatures ---
        ax = axes[7]
        ax.plot(
            x,
            y1["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"],
            color=hnht_colors[0],
            label="VSI (upper) sim",
        )
        ax.plot(
            x,
            y2["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"],
            color=hnht_colors[0],
            linestyle="dotted",
            label="VSI (upper) real",
        )
        ax.plot(
            x,
            y1["HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature"],
            color=hnht_colors[1],
            label="VSI (mid) sim",
        )
        ax.plot(
            x,
            y2["HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature"],
            color=hnht_colors[1],
            linestyle="dotted",
            label="VSI (mid) real",
        )
        ax.plot(
            x,
            y1["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"],
            color=hnht_colors[2],
            label="VSI (lower) sim",
        )
        ax.plot(
            x,
            y2["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"],
            color=hnht_colors[2],
            linestyle="dotted",
            label="VSI (lower) real",
        )

        ax.set_ylabel("Temperature in °C")
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- WMZ Producer ---
        ax = axes[8]
        ax.plot(x, y1["HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate"], color="red", label="CHP1 sim")
        ax.plot(
            x,
            y2["HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate"],
            color="red",
            linestyle="dotted",
            label="CHP1 real",
        )
        ax.plot(x, y1["HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate"], color="orange", label="CHP2 sim")
        ax.plot(
            x,
            y2["HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate"],
            color="orange",
            linestyle="dotted",
            label="CHP2 real",
        )
        ax.plot(x, y1["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate"], color="peru", label="CB sim")
        ax.plot(
            x,
            y2["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate"],
            color="peru",
            linestyle="dotted",
            label="CB real",
        )

        ax.plot(x, -y1["HNHT_VSIStorageSystem_WMZ305_sensorState_fHeatFlowRate"], color="gray", label="VSI sim")
        ax.plot(
            x,
            y2["HNHT_VSIStorageSystem_localState_fHeatFlowRate"],
            color="gray",
            linestyle="dotted",
            label="VSI real",
        )
        ax.set_ylabel("Thermal Production in kW")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- WMZ Consumer ---
        ax = axes[9]
        ax.plot(
            x, y1["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate"], color="red", label="CMH sim"
        )
        ax.plot(
            x,
            y2["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate"],
            color="red",
            linestyle="dotted",
            label="CMH real",
        )
        ax.plot(x, y1["HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate"], color="black", label="SH sim")
        ax.plot(
            x,
            y2["HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate"],
            color="black",
            linestyle="dotted",
            label="SH real",
        )
        ax.plot(
            x, y1["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"], color="green", label="HEX1 sim"
        )
        ax.plot(
            x,
            y2["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"],
            color="green",
            linestyle="dotted",
            label="HEX1 real",
        )
        ax.set_ylabel("Thermal Load in kW")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Energy Consumption ---
        ax = axes[10]
        ax.plot(
            x,
            y2["eta_without_hnht_electric_power"],
            color="darkgray",
            linestyle="dotted",
            label="ETA-Factory Electricity Consumption",
        )
        ax.plot(
            x, y1["hnht_electricity_consumption"], color=(1, 153 / 255, 51 / 255), label="Electricity Consumption sim"
        )
        ax.plot(
            x,
            y2["hnht_electricity_consumption"],
            color=(1, 153 / 255, 51 / 255),
            linestyle="dotted",
            label="Electricity Consumption real",
        )
        ax.plot(x, y1["hnht_gas_consumption"], color=(153 / 255, 76 / 255, 0), label="Gas Consumption sim")
        ax.plot(
            x,
            y2["hnht_gas_consumption"],
            color=(153 / 255, 76 / 255, 0),
            linestyle="dotted",
            label="Gas Consumption real",
        )
        ax.set_ylabel("Power in kW")
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Energy Price ---
        ax = axes[11]
        ax.plot(x, y2["price_electricity_00h"], color="black", label="El. Price")
        ax.set_ylabel("Price in €/kWh")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Reward sim---
        ax = axes[12]
        ax.plot(x, y1["electricity_costs"].cumsum(), color="orange", linestyle="--", label="Electricity Costs sim")
        ax.plot(x, y1["gas_costs"].cumsum(), color="brown", linestyle="--", label="Gas Costs sim")
        ax.plot(x, y1["temperature_costs"].cumsum(), color="red", linestyle="--", label="Temperature Costs sim")
        ax.plot(x, y1["switching_costs"].cumsum(), color="violet", linestyle="--", label="Switch Costs sim")
        ax.plot(
            x,
            y1["runtime_violation_costs"].cumsum(),
            color="green",
            linestyle="--",
            label="Runtime Violation Costs sim",
        )
        ax.plot(x, y1["maintenance_costs"].cumsum(), color="gray", linestyle="--", label="Maintenance Costs sim")
        ax.plot(x, y1["reward_total"].cumsum(), color="black", label="Total Costs sim")
        ax.set_ylabel("Costs in €")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Reward real---
        ax = axes[13]
        ax.plot(x, y2["electricity_costs"].cumsum(), color="orange", linestyle="dotted", label="Electricity Costs real")
        ax.plot(x, y2["gas_costs"].cumsum(), color="brown", linestyle="dotted", label="Gas Costs real")
        ax.plot(x, y2["temperature_costs"].cumsum(), color="red", linestyle="dotted", label="Temperature Costs real")
        ax.plot(x, y2["switching_costs"].cumsum(), color="violet", linestyle="dotted", label="Switch Costs real")
        ax.plot(
            x,
            y2["runtime_violation_costs"].cumsum(),
            color="green",
            linestyle="dotted",
            label="Runtime Violation Costs Real",
        )
        ax.plot(x, y2["maintenance_costs"].cumsum(), color="gray", linestyle="dotted", label="Maintenance Costs real")
        ax.plot(x, y2["reward_total"].cumsum(), color="black", label="Total Costs real")
        ax.set_ylabel("Costs in €")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Save Figure ---
        plt.tight_layout()
        plt.savefig(Path(self.path_results) / save_name)
        plt.close(fig)

    def render_minimal_hnht_only_real2sim(
        self,
        save_name: Path,
        real_scenario_path: Path,
    ):
        # --- Setup Figure and Subplots ---
        cm = 1 / 2.54
        fig, axes = plt.subplots(
            3, 1, figsize=(18.4 * cm, 10 * cm), dpi=200, sharex=True, gridspec_kw={"height_ratios": [1, 1, 1]}
        )
        plt.tight_layout()
        fig.subplots_adjust(left=0.08, bottom=0.01, right=0.9, top=0.99, wspace=0.2, hspace=0)

        # --- Plot Settings ---
        font_name = "Calibri"
        font_size = 11
        font_size_small = 10

        # --- Prepare Data ---
        df_real = pd.read_csv(real_scenario_path, sep=";", decimal=",")
        x = self.episode_df.index.to_numpy()
        y1 = self._ensure_reward_cost_columns(self.episode_df)
        y2 = self._ensure_reward_cost_columns(df_real)

        # --- Helper: Configure Time Ticks ---
        episode_duration = len(df_real)
        tick_interval = 6 * SECONDS_PER_HOUR / self.sampling_time
        tick_positions = np.arange(0, episode_duration, tick_interval)
        tick_labels = [str(int(pos * self.sampling_time / SECONDS_PER_HOUR)) for pos in tick_positions]

        # --- Actions Heatmap ---
        ax = axes[0]
        actions = (
            y1[
                [
                    "HNHT_CHP1System_CHP_bStatusOn",
                    "HNHT_CHP2System_CHP_bStatusOn",
                    "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_localState_bLoading",
                ]
            ]
            .apply(pd.to_numeric, errors="coerce")
            .astype(int)
            .transpose()
        )
        vmin = -0.1
        vmax = 1
        ax.imshow(actions, cmap="binary", vmin=vmin, vmax=vmax, aspect="auto", interpolation="none")
        ax.set_yticks(np.arange(len(actions)))
        ax.set_yticklabels(
            ["CHP1", "CHP2", "CB", "VSI On", "VSI Load"],
            rotation=0,
            ha="right",
            fontsize=font_size,
            fontname=font_name,
        )
        ax.grid(which="minor", color="w", linestyle="-", linewidth=1)

        # get the rgb colors for the legend
        cmap = plt.get_cmap("binary")
        norm = mcolors.Normalize(vmin=vmin, vmax=vmax)
        custom_lines = [
            Line2D([0], [0], color=cmap(norm(0))[:3], lw=4),
            Line2D([0], [0], color=cmap(norm(1))[:3], lw=4),
        ]

        ax.legend(
            custom_lines,
            ["False", "True"],
            bbox_to_anchor=(1.0, 0.5),
            loc="center left",
            ncol=1,
            prop={"family": font_name, "size": font_size_small},
        )
        ax.set_title("Operating States Simulation", fontsize=font_size, fontname=font_name)
        ax.tick_params(axis="x", pad=-10)  # Negative padding pulls elements closer

        ax = axes[1]
        actions = (
            y2[
                [
                    "HNHT_CHP1System_CHP_bStatusOn",
                    "HNHT_CHP2System_CHP_bStatusOn",
                    "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_controlState_bStatusOn",
                    "HNHT_VSIStorageSystem_localState_bLoading",
                ]
            ]
            .astype(int)
            .transpose()
        )
        ax.imshow(actions, cmap="binary", vmin=vmin, vmax=vmax, aspect="auto", interpolation="none")
        ax.set_yticks(np.arange(len(actions)))
        ax.set_yticklabels(
            ["CHP1", "CHP2", "CB", "VSI On", "VSI Load"],
            rotation=0,
            ha="right",
            fontsize=font_size,
            fontname=font_name,
        )
        ax.grid(which="minor", color="w", linestyle="-", linewidth=1)
        ax.set_title("Operating States Real System", fontsize=font_size, fontname=font_name)

        # get the rgb colors for the legend
        ax.legend(
            custom_lines,
            ["False", "True"],
            bbox_to_anchor=(1.0, 0.5),
            loc="center left",
            ncol=1,
            prop={"family": font_name, "size": font_size_small},
        )

        # --- HNHT Buffer Temperatures ---
        ax = axes[2]
        ax.plot(
            x,
            (
                y1["HNHT_localState_fUpperTemperature"]
                + y1["HNHT_localState_fMidTemperature"]
                + y1["HNHT_localState_fLowerTemperature"]
            )
            / 3,
            color="black",
            label="Buffer sim.",
        )
        ax.plot(
            x,
            (
                y2["HNHT_localState_fUpperTemperature"]
                + y2["HNHT_localState_fMidTemperature"]
                + y2["HNHT_localState_fLowerTemperature"]
            )
            / 3,
            color="black",
            linestyle="dotted",
            label="Buffer real",
        )

        ax.plot(
            x,
            (
                y1["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"]
                + y1["HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature"]
                + y1["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"]
            )
            / 3,
            color="gray",
            label="VSI sim.",
        )
        ax.plot(
            x,
            (
                y2["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"]
                + y2["HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature"]
                + y2["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"]
            )
            / 3,
            color="gray",
            linestyle="dotted",
            label="VSI real",
        )

        ax.set_ylabel("T in °C", fontsize=font_size, fontname=font_name)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), prop={"family": font_name, "size": font_size_small})
        ax.grid(alpha=0.3)
        ax.set_title("Storage Temperatures", fontsize=font_size, fontname=font_name)

        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=0, fontsize=font_size, fontname=font_name)
        ax.set_xlabel("Time in hours", fontsize=font_size, fontname=font_name, labelpad=2)

        # --- Save Figure ---
        plt.tight_layout()
        plt.savefig(Path(self.path_results) / save_name, bbox_inches="tight", pad_inches=0.02)
        plt.close(fig)


class ComparisonPlotter:
    def __init__(self, path_results: Path):
        self.path_results = path_results

    def render_bar_plot(self, results_to_compare: dict, metric_to_compare: dict, save_name: Path):
        """
        results_to_compare: dict with names as keys and paths to the results json as values
        metric_to_compare: dict with metric names as keys and "min" or "max" as values
        """

        # Load all results
        all_results = {}
        for name, path in results_to_compare.items():
            with Path.open(path, "r") as f:
                all_results[name] = json.load(f)

        # Create color mapping for each result
        colors = plt.cm.tab10(np.linspace(0, 1, len(all_results)))
        color_map = {name: colors[i] for i, name in enumerate(all_results.keys())}

        # Determine number of subplots
        n_metrics = len(metric_to_compare)
        n_cols = min(2, n_metrics)
        n_rows = int(np.ceil(n_metrics / n_cols))

        # Create figure
        fig, axes = plt.subplots(n_rows, n_cols, figsize=(7 * n_cols, 5 * n_rows))
        if n_metrics == 1:
            axes = np.array([axes])
        axes = axes.flatten()

        # Iterate through all metrics
        for idx, (metric_key, target) in enumerate(metric_to_compare.items()):
            ax = axes[idx]

            # Collect values for this metric from all results
            values = {}
            unit = None

            # Find the metric in the nested structure
            for name, result_data in all_results.items():
                found = False
                for _, metrics in result_data.items():
                    if metric_key in metrics:
                        value = metrics[metric_key]["value"]
                        values[name] = value if value is not None and np.isfinite(value) else None
                        if unit is None:
                            unit = metrics[metric_key]["unit"]
                        found = True
                        break
                if not found:
                    values[name] = None

            # Filter None values for determining the best value
            valid_values = {k: v for k, v in values.items() if v is not None}

            if not valid_values:
                ax.text(0.5, 0.5, f"No data for {metric_key}", ha="center", va="center", transform=ax.transAxes)
                continue

            # Determine best value
            best_value = min(valid_values.values()) if target.lower() == "min" else max(valid_values.values())

            conventional_value = values.get("conventional")

            # Mark best value with dashed line
            ax.axhline(
                y=best_value,
                color="green",
                linestyle="--",
                linewidth=1,
            )
            ax.axhline(
                y=conventional_value if conventional_value is not None else np.nan,
                color="gray",
                linestyle="--",
                linewidth=1,
            )

            # Create bar plot
            names = list(values.keys())
            vals = [values[name] if values[name] is not None else np.nan for name in names]
            bar_colors = [color_map[name] for name in names]

            x_pos = np.arange(len(names))
            bars = ax.bar(x_pos, vals, color=bar_colors, alpha=0.8, edgecolor="black", linewidth=1.5)

            # Formatting
            ax.set_ylabel(unit, fontsize=11)
            ax.set_title(f"{metric_key}", fontsize=12, fontweight="bold", pad=10)
            ax.set_xticks(x_pos)
            ax.set_xticklabels(names, rotation=45, ha="right")
            ax.grid(axis="y", alpha=0.3, linestyle="--")

            # Add values above bars
            for i, (bar, val) in enumerate(zip(bars, vals, strict=True)):
                if values[names[i]] is not None:
                    height = bar.get_height()
                    ax.text(
                        bar.get_x() + bar.get_width() / 2.0, height, f"{val:.2f}", ha="center", va="bottom", fontsize=9
                    )

        # Remove unused subplots
        for idx in range(n_metrics, len(axes)):
            fig.delaxes(axes[idx])

        plt.tight_layout()
        plt.savefig(Path(self.path_results) / save_name, dpi=300, bbox_inches="tight")
        plt.close(fig)
