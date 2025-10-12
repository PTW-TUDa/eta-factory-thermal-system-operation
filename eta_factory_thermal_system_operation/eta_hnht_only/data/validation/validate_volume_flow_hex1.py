import logging
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


class FleximPlotter:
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

    def render_flexim_comparison(self, flexim_data, save_name: Path):  # noqa: PLR0915
        # --- Setup Figure and Subplots ---
        fig, axes = plt.subplots(
            4,
            1,
            figsize=(35, 15),
            dpi=200,
            sharex=True,
            gridspec_kw={"height_ratios": [0.5, 0.5, 0.5, 0.5]},
        )
        plt.tight_layout()
        fig.subplots_adjust(left=0.1, bottom=0.05, right=0.8, top=0.95, wspace=0.2, hspace=0.05)

        # --- Prepare Data ---
        x = self.episode_df.index.to_numpy()
        y = self.episode_df
        flexim = flexim_data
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

        invalid_mask = y["HNHT.VSIStorageSystem.localState.bLoading"] == 1
        # Find continuous regions where data is invalid
        diff = np.diff(np.concatenate(([0], invalid_mask.astype(int), [0])))
        invalid_start_indices = np.where(diff == 1)[0]
        invalid_end_indices = np.where(diff == -1)[0]

        # --- Actions Heatmap ---
        ax = axes[0]
        actions = (
            y[
                [
                    "HNHT.CHP1System.CHP.bStatusOn",
                    "HNHT.CHP2System.CHP.bStatusOn",
                    "HNHT.CondensingBoilerSystem.controlState.bStatusOn",
                    "HNHT.VSIStorageSystem.controlState.bStatusOn",
                    "HNHT.VSIStorageSystem.localState.bLoading",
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

        # --- Volume Flows ---

        ax = axes[1]
        ax.plot(
            x,
            y["HNHT.HeatExchanger1System.WMZxxx.sensorState.fVolumeFlowRate"],
            color="black",
            linestyle="--",
            label="calculated volume flow hex1",
        )
        ax.plot(
            x,
            y["HNHT.HeatExchanger1System.WMZxxx.sensorState.fVolumeFlowRate"] * vol_flow_corr_factor,
            color="black",
            label="calculated volume flow hex1 with correction",
        )
        ax.plot(x, flexim["F_FLOW"], color="green", label="FLEXIM HEX1")
        ax.plot(
            x,
            y["HNHT_HNLT.HeatExchanger1System.PU315.localState.fVolumeFlowRate"],
            color="grey",
            linestyle="--",
            label="PU315 Volume Flow",
        )

        # Shade each invalid region
        for start, end in zip(invalid_start_indices, invalid_end_indices, strict=False):
            ax.axvspan(
                x[start],
                x[end - 1],
                alpha=0.5,
                color="gray",
                label="Invalid (bLoading=1)" if start == invalid_start_indices[0] else "",
            )

        ax.set_ylabel("Volume Flow in m^3/h")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        # --- Heat Flows ---
        ax = axes[2]
        ax.plot(x, y["HNHT_HNLT.HeatExchanger1System.WMZ215.sensorState.fHeatFlowRate"], color="black", label="HEX1")
        ax.plot(x, -flexim["Q_FLOW"], color="green", label="FLEXIM HEX1")

        # Shade each invalid region
        for start, end in zip(invalid_start_indices, invalid_end_indices, strict=False):
            ax.axvspan(
                x[start],
                x[end - 1],
                alpha=0.5,
                color="gray",
                label="Invalid (bLoading=1)" if start == invalid_start_indices[0] else "",
            )

        ax.set_ylabel("Thermal Load in kW")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        ax = axes[3]
        ax.plot(x, flexim["T1"], color="blue", label="FLEXIM Return Temperature HEX1")
        ax.plot(x, flexim["T2"], color="red", label="FLEXIM Feed Temperature HEX1")
        ax.plot(x, y["HNHT.localState.fUpperTemperature"], color="black", linestyle="--", label="HNHT Buffer (upper)")
        ax.plot(
            x,
            y["HNHT_HNLT.HeatExchanger1System.PU315.localState.fTemperatureExternal"],
            color="grey",
            linestyle="--",
            label="PU315 External Temperature",
        )

        ax.set_ylabel("Temperature in °C")
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=45)
        ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize="x-small")
        ax.grid(alpha=0.1)

        plt.tight_layout()
        plt.savefig(Path(self.path_results) / save_name)
        plt.close(fig)


if __name__ == "__main__":
    EPISODE_DURATION = 259200
    SAMPLING_TIME = 30

    episode_df = pd.read_csv(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/eta_hnht_only_live_20251002/experiment_1_000-01_episode.csv",
        sep=";",
        decimal=",",
        index_col=0,
    )

    df_flexim = pd.read_csv(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/validation_measurement_20251002/Flexim_log_20251002.txt",
        sep=";",
        decimal=",",
        skipinitialspace=True,
    )

    df_flexim["datetime"] = pd.to_datetime(df_flexim.iloc[:, 0], format="%Y/%m/%d %H:%M:%S,%f")
    df_flexim = df_flexim.set_index("datetime")
    df_flexim = df_flexim.iloc[:, 2:]
    df_flexim = df_flexim.resample("30s").mean()
    df_flexim = df_flexim.iloc[: int(EPISODE_DURATION / SAMPLING_TIME)]

    ### find correction factor

    # Create valid mask (inverse of invalid mask)
    invalid_mask = episode_df["HNHT.VSIStorageSystem.localState.bLoading"] == 1
    valid_mask = ~invalid_mask.to_numpy()

    # Get measured and calculated values (only valid data points)
    measured = df_flexim["F_FLOW"].to_numpy()[valid_mask]
    calculated = episode_df["HNHT.HeatExchanger1System.WMZxxx.sensorState.fVolumeFlowRate"].to_numpy()[valid_mask]

    # remove value if either Nan in measured or calculated values
    mask_no_nan = ~(np.isnan(measured) | np.isnan(calculated))
    measured = measured[mask_no_nan]
    calculated = calculated[mask_no_nan]

    rmse = np.sqrt(np.mean((measured - calculated) ** 2))
    logger.info("RMSE before correction: %.4f m³/h", rmse)

    # find correction factor for min RMSE
    vol_flow_corr_factor = np.sum(measured * calculated) / np.sum(calculated**2)

    rmse_min = np.sqrt(np.mean((measured - calculated * vol_flow_corr_factor) ** 2))
    logger.info("Correction factor: %.3f", vol_flow_corr_factor)
    logger.info("RMSE with correction: %.4f m³/h", rmse_min)

    # plot results
    plotter = FleximPlotter(
        path_results=Path("eta_factory_thermal_system_operation/eta_hnht_only/data/validation/"),
        episode_df=episode_df,
        sampling_time=SAMPLING_TIME,
        episode_duration=EPISODE_DURATION,
        episode_datetime_begin=datetime(2025, 10, 2, 17, 44, 44, 279755, tzinfo=ZoneInfo(key="Europe/Berlin")),
    )

    plotter.render_flexim_comparison(flexim_data=df_flexim, save_name="validation_volume_flow_hex1.png")
