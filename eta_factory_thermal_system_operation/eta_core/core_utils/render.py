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

    _STATUS_COLUMNS: ClassVar[dict[str, str]] = {
        "HNHT_CHP1System_CHP_bStatusOn": "HNHT CHP1System",
        "HNHT_CHP2System_CHP_bStatusOn": "HNHT CHP2System",
        "HNHT_CondensingBoilerSystem_controlState_bStatusOn": "HNHT CondensingBoilerSystem",
        "HNHT_VSIStorageSystem_controlState_bStatusOn": "HNHT VSIStorageSystem",
        "HNHT_HNLT_HeatExchanger1System_controlState_bStatusOn": "HNHT_HNLT HeatExchanger1System",
        "HNHT_HNLT_HeatPump1System_controlState_bStatusOn": "HNHT_HNLT HeatPump1System",
        "HNLT_CN_HeatPump2System_controlState_bStatusOn": "HNLT_CN HeatPump2System",
        "CN_eChillerSystem_controlState_bStatusOn": "CN eChillerSystem",
        "HNHT_VSIStorageSystem_localState_bLoading": "HNHT VSI loading",
        "HNLT_HVFASystem_controlState_bStatusOn": "HNLT HVFA",
        "CN_HVFASystem_controlState_bStatusOn": "CN HVFA",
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
            "HNLT_Consumer_WMZxxx_sensorState_fHeatFlowRate": "Consumer WMZxxx",
            "HNLT_HVFASystem_WMZ7x0_sensorState_fHeatFlowRate": "HVFASystem WMZ7x0",
            "HNLT_HVFASystem_WMZx05_sensorState_fHeatFlowRate": "HVFASystem WMZx05",
        },
        "HNLT_CN": {
            "HNLT_CN_HeatPump2System_WMZ146_sensorState_fHeatFlowRate": "HeatPump2System WMZ146",
            "HNLT_CN_HeatPump2System_WMZ246_sensorState_fHeatFlowRate": "HeatPump2System WMZ246",
            "HNLT_CN_InnerCapillaryTubeMats_WMZxxx_sensorState_fHeatFlowRate": "InnerCapillaryTubeMats WMZxxx",
            "HNLT_CN_UnderfloorHeating_WMZxxx_sensorState_fHeatFlowRate": "UnderfloorHeating WMZxxx",
        },
        "CN": {
            "CN_CentralMachineSupply_WMZxxx_sensorState_fHeatFlowRate": "CentralMachineSupply WMZxxx",
            "CN_eChillerSystem_WMZ138_sensorState_fHeatFlowRate": "eChillerSystem WMZ138",
            "CN_HVFASystem_WMZ7x0_sensorState_fHeatFlowRate": "HVFASystem WMZ7x0",
            "CN_HVFASystem_WMZx05_sensorState_fHeatFlowRate": "HVFASystem WMZx05",
        },
    }

    def render_core_sim_episode(self, save_name: Path) -> None:
        """Plot core states and signed power readings; stored temperatures are in Kelvin."""
        if self.episode_df.empty:
            raise ValueError("Cannot render an empty episode.")
        y = self.episode_df
        times = [self.episode_datetime_begin + timedelta(seconds=i * self.sampling_time) for i in range(len(y))]
        fig, axes = plt.subplots(12, 1, figsize=(16, 32), sharex=True)
        try:
            self._plot_status(axes[0], times)
            for ax, network in zip(axes[1:4], ("HNHT", "HNLT", "CN"), strict=True):
                self._plot_temperatures(ax, times, network)

            scenario = {
                **{
                    f"Strategy_localState_bAlgorithmPermission_{network}": f"{network} permission"
                    for network in ("HNHT", "HNLT", "CN")
                },
                "bHeatingModeActivated": "Heating mode",
                "bProductionModeActivated": "Production mode",
            }
            for column, label in scenario.items():
                axes[4].step(times, y[column], where="post", label=label)
            axes[4].set(title="Scenario Information", ylabel="True / False", yticks=[0, 1], ylim=(-0.1, 1.1))

            axes[5].plot(times, y["core_electricity_consumption"], color="orange", label="Core net electricity")
            axes[5].plot(times, y["core_gas_consumption"], color="saddlebrown", label="Core gas")
            axes[5].plot(
                times,
                y["eta_without_hnht_electric_power"],
                color="darkgray",
                linestyle="--",
                label="Factory electricity excluding HNHT (scenario)",
            )
            axes[5].set(title="Energy Consumption", ylabel="Power [kW]")
            axes[6].plot(times, y["price_electricity_00h"], color="black", label="Electricity")
            axes[6].set(title="Energy Price", ylabel="Price [EUR/kWh]")

            for ax, (network, columns) in zip(axes[7:], self._HEAT_METERS.items(), strict=True):
                for column, label in columns.items():
                    ax.plot(times, y[column], label=label)
                ax.axhline(0, color="gray", linewidth=0.5)
                ax.set(title=f"{network} Heat Meters ? Production and Consumption", ylabel="Heat flow [kW]")

            for ax in axes[1:]:
                ax.grid(alpha=0.2)
                ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize="small")
            locator = mdates.AutoDateLocator()
            axes[-1].xaxis.set_major_locator(locator)
            axes[-1].xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
            axes[-1].set_xlabel("Time")
            fig.align_ylabels(axes[1:])
            fig.tight_layout()
            fig.savefig(Path(self.path_results) / save_name, dpi=150)
        finally:
            plt.close(fig)

    def _plot_status(self, ax, times) -> None:
        actions = self.episode_df[list(self._STATUS_COLUMNS)].to_numpy(dtype=float).T
        edges = mdates.date2num([*times, times[-1] + timedelta(seconds=self.sampling_time)])
        ax.pcolormesh(edges, np.arange(len(actions) + 1), actions, cmap="Reds", vmin=0, vmax=1)
        ax.set_yticks(np.arange(len(actions)) + 0.5, labels=list(self._STATUS_COLUMNS.values()))
        ax.invert_yaxis()
        ax.set_title("On/Off")
        cmap = plt.get_cmap("Reds")
        ax.legend(
            handles=[Patch(color=cmap(0.0), label="Off"), Patch(color=cmap(1.0), label="On")],
            loc="center left",
            bbox_to_anchor=(1.01, 0.5),
        )

    def _plot_temperatures(self, ax, times, network: str) -> None:
        storage = (
            ("VSI", "HNHT_VSIStorageSystem_VSIStorage_localState")
            if network == "HNHT"
            else ("HVFA", f"{network}_HVFASystem_localStorageState")
        )
        for (label, prefix), color in zip(
            [("Buffer", f"{network}_localState"), storage], ("tab:blue", "tab:orange"), strict=True
        ):
            for layer, style in (("Upper", "-"), ("Mid", ":"), ("Lower", "--")):
                ax.plot(
                    times,
                    self.episode_df[f"{prefix}_f{layer}Temperature"] - 273.15,
                    color=color,
                    linestyle=style,
                    label=f"{label} ({layer.lower()})",
                )
        ax.set(title=f"{network} Temperatures (Buffer and {storage[0]})", ylabel="Temperature [?C]")
