"""Post-process and render live HNHT episode data."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.common.data_processing import apply_threshold_to_column, replace_nan
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.evaluation import EpisodeEvaluator
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.render import MetricRender, Plotter

HEAT_FLOW_COLUMNS = [
    "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate",
    "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate",
    "HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate",
    "HNHT_VSIStorageSystem_localState_fHeatFlowRate",
    "HNHT_VSIStorageSystem_WMZ305_sensorState_fHeatFlowRate",
    "HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate",
    "HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate",
    "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate",
]
VOLUME_FLOW_COLUMNS = [
    "HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fVolumeFlowRate",
    "HNHT_StaticHeatingSystem_WMZ350_sensorState_fVolumeFlowRate",
]


@dataclass(frozen=True)
class LiveEpisodeRenderResult:
    """Data and filenames produced by a live episode render."""

    episode_df: pd.DataFrame
    episode_evaluation: dict
    file_names: dict[str, Path]


def clean_live_episode_dataframe(episode_df: pd.DataFrame) -> pd.DataFrame:
    """Apply the sensor cleanup used by the live environment render."""
    cleaned_df = apply_threshold_to_column(
        episode_df.copy(), HEAT_FLOW_COLUMNS, lower_threshold=-10000, upper_threshold=10000
    )
    cleaned_df = replace_nan(cleaned_df, HEAT_FLOW_COLUMNS)
    cleaned_df = apply_threshold_to_column(cleaned_df, VOLUME_FLOW_COLUMNS, lower_threshold=0, upper_threshold=10)
    return replace_nan(cleaned_df, VOLUME_FLOW_COLUMNS)


def build_live_real2sim_dataframe(episode_df: pd.DataFrame) -> pd.DataFrame:
    """Build the real-to-simulation input produced by the live render."""
    real2sim_df = pd.DataFrame(
        {
            "static_heating_thermal_load": -episode_df["HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate"],
            "central_machine_heating_thermal_load": -episode_df[
                "HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate"
            ],
            "hex1_thermal_load": -episode_df["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"],
            "central_machine_heating_volume_flow": episode_df[
                "HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fVolumeFlowRate"
            ],
            "static_heating_volume_flow": episode_df["HNHT_StaticHeatingSystem_WMZ350_sensorState_fVolumeFlowRate"],
            "hex1_volume_flow_hnht": episode_df["HNHT_HeatExchanger1System_WMZxxx_sensorState_fVolumeFlowRate"],
            "bproductionmodeactivated": episode_df["bProductionModeActivated"].astype(float),
            "bheatingmodeactivated": episode_df["bHeatingModeActivated"].astype(float),
            "t_amb": episode_df["T_ambient"],
            "electricity_price_sin": episode_df["price_electricity_00h"],
            "eta_without_hnht_electric_power": episode_df["eta_without_hnht_electric_power"],
            "buffer_storage_upper_temperature": episode_df["HNHT_localState_fUpperTemperature"],
            "buffer_storage_mid_temperature": episode_df["HNHT_localState_fMidTemperature"],
            "buffer_storage_lower_temperature": episode_df["HNHT_localState_fLowerTemperature"],
            "vsi_storage_upper_temperature": episode_df[
                "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"
            ],
            "vsi_storage_mid_temperature": episode_df["HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature"],
            "vsi_storage_lower_temperature": episode_df[
                "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"
            ],
            "time": episode_df["time"],
            "electricity_price_euro_per_kWh": episode_df["price_electricity_00h"],
            "feed_in_tariff_euro_per_kWh": episode_df["feed_in_tariff"],
            "chp_remuneration_self_consumption_euro_per_kWh": episode_df["chp_remuneration_self_consumption"],
            "electricity_CO2_intensity_gCO2_per_kWh": episode_df["electricity_CO2_intensity_gCO2_per_kWh"],
            "gas_CO2_intensity_gCO2_per_kWh": episode_df["gas_CO2_intensity_gCO2_per_kWh"],
            "gas_price_euro_per_kWh": episode_df["price_gas_00h"],
        }
    )
    return real2sim_df.set_index("time")


class LiveEpisodeRenderer:
    """Create the complete set of artifacts for a live HNHT episode."""

    def __init__(self, path_results: Path | str, sampling_time: float, episode_duration: float) -> None:
        self.path_results = Path(path_results)
        self.sampling_time = sampling_time
        self.episode_duration = episode_duration

    def render(
        self,
        episode_df: pd.DataFrame,
        file_name_prefix: str,
        *,
        save_raw: bool,
    ) -> LiveEpisodeRenderResult:
        """Clean, evaluate, and render one live episode."""
        file_names = {
            "episode": Path(f"{file_name_prefix}_episode.csv"),
            "episode_raw": Path(f"{file_name_prefix}_episode_raw.csv"),
            "real2sim": Path(f"{file_name_prefix}_episode_real2sim.csv"),
            "evaluation": Path(f"{file_name_prefix}_episode_evaluation.json"),
            "evaluation_pdf": Path(f"{file_name_prefix}_episode_evaluation.pdf"),
            "plot": Path(f"{file_name_prefix}_episode.png"),
        }

        if save_raw:
            episode_df.to_csv(self.path_results / file_names["episode_raw"], sep=";", decimal=",")

        processed_df = clean_live_episode_dataframe(episode_df)
        processed_df.to_csv(self.path_results / file_names["episode"], sep=";", decimal=",")
        build_live_real2sim_dataframe(processed_df).to_csv(
            self.path_results / file_names["real2sim"], sep=";", decimal=",", index=True
        )

        evaluator = EpisodeEvaluator(self.path_results, processed_df, self.sampling_time, self.episode_duration)
        evaluation = evaluator.evaluate_hnht_only_episode(save_name=file_names["evaluation"])
        MetricRender(self.path_results).render_hnht_only_evaluation_metrics(file_names["evaluation_pdf"], evaluation)
        Plotter(
            self.path_results,
            processed_df,
            self.sampling_time,
            self.episode_duration,
            pd.to_datetime(processed_df["time"].iloc[0]).to_pydatetime(),
        ).render_hnht_only_live_episode(file_names["plot"])

        return LiveEpisodeRenderResult(processed_df, evaluation, file_names)
