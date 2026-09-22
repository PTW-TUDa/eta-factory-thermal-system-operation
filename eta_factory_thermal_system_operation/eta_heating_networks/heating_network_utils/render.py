from datetime import datetime, timedelta
from pathlib import Path
from typing import ClassVar

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import gridspec
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Patch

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

                data = [[k, f"{v['value']}", v["unit"]] for k, v in metrics.items()]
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

    _STATUS_GROUPS: ClassVar[dict[str, dict[str, str]]] = {
        "HNHT": {
            "HNHT_CHP1System_CHP_bStatusOn": "CHP1System",
            "HNHT_CHP2System_CHP_bStatusOn": "CHP2System",
            "HNHT_CondensingBoilerSystem_controlState_bStatusOn": "CondensingBoilerSystem",
            "HNHT_VSIStorageSystem_controlState_bStatusOn": "VSIStorageSystem",
            "HNHT_VSIStorageSystem_localState_bLoading": "VSI loading",
        },
        "HNHT_HNLT": {
            "HNHT_HNLT_HeatExchanger1System_controlState_bStatusOn": "HeatExchanger1System",
            "HNHT_HNLT_HeatPump1System_controlState_bStatusOn": "HeatPump1System",
        },
        "HNLT": {
            "HNLT_HVFASystem_controlState_bStatusOn": "HVFASystem",
            "HNLT_HVFASystem_bLoading": "HVFA loading",
            "HNLT_OuterCapillaryTubeMats_controlState_bStatusOn": "OuterCapillaryTubeMats",
        },
    }

    _HEAT_METERS: ClassVar[dict[str, dict[str, str]]] = {
        "HNHT": {
            "HNHT_Consumer_WMZxxx_sensorState_fHeatFlowRate": "Consumer WMZxxx",
            "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate": "CHP1System WMZ32x",
            "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate": "CHP2System WMZ32x",
            "HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate": "CondensingBoilerSystem WMZ331",
            "HNHT_VSIStorageSystem_WMZ305_sensorState_fHeatFlowRate": "VSIStorageSystem WMZ305",
        },
        "HNHT_HNLT": {
            "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate": "HeatExchanger1System WMZ215",
            "HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate": "HeatPump1System WMZ342",
        },
        "HNLT": {
            "HNLT_Producer_WMZxxx_sensorState_fHeatFlowRate": "Producer WMZxxx",
            "HNLT_OuterCapillaryTubeMats_WMZ235_sensorState_fHeatFlowRate": "OuterCapillaryTubeMats WMZ235",
            "HNLT_HVFASystem_WMZ7x0_sensorState_fHeatFlowRate": "HVFASystem WMZ7x0",
            "HNLT_HVFASystem_WMZx05_sensorState_fHeatFlowRate": "HVFASystem WMZx05",
        },
        "HNLT_CN": {
            "HNLT_CN_InnerCapillaryTubeMats_WMZxxx_sensorState_fHeatFlowRate": "InnerCapillaryTubeMats WMZxxx",
            "HNLT_CN_UnderfloorHeating_WMZxxx_sensorState_fHeatFlowRate": "UnderfloorHeating WMZxxx",
        },
    }

    def render_heating_networks_sim_episode(self, save_name: Path) -> None:
        """Plot network states and signed power readings; state temperatures are in °C."""
        if self.episode_df.empty:
            raise ValueError("Cannot render an empty episode.")
        y = self.episode_df
        times = [self.episode_datetime_begin + timedelta(seconds=i * self.sampling_time) for i in range(len(y))]
        fig, axes = plt.subplots(
            13,
            1,
            figsize=(16, 31),
            sharex=True,
            gridspec_kw={"height_ratios": [1.25, 0.65, 1, 1, 1, 1 / 3, 1 / 3, 1, 1, 1, 1, 1, 1]},
        )
        try:
            for ax, (network, columns) in zip(axes[:3], self._STATUS_GROUPS.items(), strict=True):
                self._plot_status(ax, times, network, columns)
            for ax, network in zip(axes[3:5], ("HNHT", "HNLT"), strict=True):
                self._plot_temperatures(ax, times, network)

            self._plot_binary_signals(
                axes[5],
                times,
                (
                    ("Strategy_localState_bAlgorithmPermission_HNHT", "HNHT permission"),
                    ("Strategy_localState_bAlgorithmPermission_HNLT", "HNLT permission"),
                ),
                "Algorithm Permission",
            )
            self._plot_binary_signals(
                axes[6],
                times,
                (("bHeatingModeActivated", "Heating mode"), ("bProductionModeActivated", "Production mode")),
                "Operating Mode",
            )

            axes[7].plot(times, y["electricity_consumption"], color="orange", label="Modeled net electricity")
            axes[7].plot(times, y["gas_consumption"], color="saddlebrown", label="Modeled gas")
            axes[7].plot(
                times,
                y["eta_without_hnht_hnlt_electric_power"],
                color="darkgray",
                linestyle="--",
                label="Factory electricity excluding HNHT and HNLT (scenario)",
            )
            axes[7].set(title="Energy Consumption", ylabel="Power in kW")
            axes[8].plot(times, y["price_electricity_00h"], color="black", label="Electricity")
            axes[8].set(title="Energy Price", ylabel="Price in EUR/kWh")

            for ax, (network, columns) in zip(axes[9:], self._HEAT_METERS.items(), strict=True):
                for column, label in columns.items():
                    ax.plot(times, y[column], label=label)
                ax.axhline(0, color="gray", linewidth=0.5)
                ax.set(title=f"{network} Heat Meters: Production and Consumption", ylabel="Heat flow in kW")

            for ax in axes[3:]:
                ax.grid(alpha=0.2)
                ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize="small")
            locator = mdates.AutoDateLocator(minticks=5, maxticks=9)
            axes[-1].xaxis.set_major_locator(locator)
            axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d.%m.%Y\n%H:%M"))
            axes[-1].set_xlabel("Date and time")
            fig.align_ylabels(axes[1:])
            fig.tight_layout()
            fig.savefig(Path(self.path_results) / save_name, dpi=150)
        finally:
            plt.close(fig)

    def _plot_status(self, ax, times, network: str, columns: dict[str, str]) -> None:
        # Older episodes were recorded before the HVFA loading signal was added.
        if "HNLT_HVFASystem_bLoading" in columns and "HNLT_HVFASystem_bLoading" not in self.episode_df:
            columns = {name: label for name, label in columns.items() if name != "HNLT_HVFASystem_bLoading"}
        actions = self.episode_df[list(columns)].to_numpy(dtype=float).T
        edges = mdates.date2num([*times, times[-1] + timedelta(seconds=self.sampling_time)])
        ax.pcolormesh(edges, np.arange(len(actions) + 1), actions, cmap="Reds", vmin=0, vmax=1)
        ax.set_yticks(np.arange(len(actions)) + 0.5, labels=list(columns.values()))
        ax.invert_yaxis()
        ax.set_title(f"{network} On/Off")
        cmap = plt.get_cmap("Reds")
        ax.legend(
            handles=[Patch(color=cmap(0.0), label="Off"), Patch(color=cmap(1.0), label="On")],
            loc="center left",
            bbox_to_anchor=(1.01, 0.5),
        )

    def _plot_binary_signals(self, ax, times, columns: tuple[tuple[str, str], ...], title: str) -> None:
        for (column, label), color, dashes in zip(columns, ("black", "gray"), ((0, (6, 3)), (0, (2, 2))), strict=True):
            ax.step(times, self.episode_df[column], where="post", color=color, linestyle=dashes, label=label)
        ax.set(title=title, ylabel="True / False", yticks=[0, 1], ylim=(-0.1, 1.1))

    def _plot_temperatures(self, ax, times, network: str) -> None:
        storage = (
            ("VSI", "HNHT_VSIStorageSystem_VSIStorage_localState")
            if network == "HNHT"
            else (
                "HVFA",
                "HNLT_HVFASystem_localStorageState",
            )
        )
        colors = ("red", "orange") if network == "HNHT" else ("green", "lightgreen")
        for (label, prefix), color in zip([("Buffer", f"{network}_localState"), storage], colors, strict=True):
            for layer, style in (("Upper", "-"), ("Mid", ":"), ("Lower", "--")):
                ax.plot(
                    times,
                    self.episode_df[f"{prefix}_f{layer}Temperature"],
                    color=color,
                    linestyle=style,
                    label=f"{label} ({layer.lower()})",
                )
        ax.set(title=f"{network} Temperatures (Buffer and {storage[0]})", ylabel="Temperature in °C")
