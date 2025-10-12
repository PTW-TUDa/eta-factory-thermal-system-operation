import json
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.common import metrics


def np_encoder(obj):
    if isinstance(obj, (np.integer, np.int64)):
        return int(obj)
    if isinstance(obj, (np.floating, np.float64)):
        return float(obj)
    raise TypeError(f"Object of type {type(obj)} not serializable")


class EpisodeEvaluator:
    def __init__(
        self,
        path_results: Path,
        episode_df: pd.DataFrame,
        sampling_time: float,
        episode_duration: float,
    ) -> None:
        self.path_results = path_results
        self.episode_df = episode_df
        self.sampling_time = sampling_time
        self.episode_duration = episode_duration

    def evaluate_hnht_only_episode(self, save_name: Path):
        """
        Evaluates an HNHT only episode with relevant performance metrcis based on the episode dataframe and returns
        the results in json format.

        """

        ### Energy Consumption ###

        # convert from seconds to hours
        sampling_time_in_hours = self.sampling_time / (60 * 60)
        episode_duration_in_hours = self.episode_duration / (60 * 60)

        with Path.open("eta_factory_thermal_system_operation/eta_hnht_only/data/eta_hnht_only_system.json") as file:
            hnht_only_system_data = json.load(file)

        energy_consumption_electrical_sum = round(
            (self.episode_df["hnht_electricity_consumption"] * sampling_time_in_hours).sum(), 2
        )
        energy_consumption_gas_sum = round((self.episode_df["hnht_gas_consumption"] * sampling_time_in_hours).sum(), 2)

        energy_consumption_sum = energy_consumption_electrical_sum + energy_consumption_gas_sum

        ### Costs ###
        gas_price = 0.08  # [€/kWh]

        # calculate the chp el production, which should be rewarded
        rewarded_hnht_energy_production = np.where(
            self.episode_df["eta_without_hnht_electric_power"] + self.episode_df["hnht_electricity_consumption"] > 0,
            self.episode_df["hnht_electricity_consumption"],
            self.episode_df["eta_without_hnht_electric_power"],
        )
        # if el is fed into grid, only reward the factory supply, otherwise the total chp generation

        energy_costs_electrical_sum = metrics.calcuate_energy_costs(
            rewarded_hnht_energy_production,
            self.episode_df["s_price_electricity_00h"],
            sampling_time=self.sampling_time,
        )
        energy_costs_gas_sum = metrics.calcuate_energy_costs(
            self.episode_df["hnht_gas_consumption"], gas_price, sampling_time=self.sampling_time
        )

        energy_costs_sum = energy_costs_electrical_sum + energy_costs_gas_sum  # [€]

        chp1_operational_costs = metrics.calculate_operational_costs(
            self.episode_df["HNHT.CHP1System.CHP.bStatusOn"],
            hnht_only_system_data["chp1"]["maintenance_costs"]["value"],
            self.sampling_time,
        )
        chp2_operational_costs = metrics.calculate_operational_costs(
            self.episode_df["HNHT.CHP2System.CHP.bStatusOn"],
            hnht_only_system_data["chp2"]["maintenance_costs"]["value"],
            self.sampling_time,
        )

        maintenance_costs_sum = chp1_operational_costs + chp2_operational_costs  # [€]

        total_costs = energy_costs_sum + maintenance_costs_sum

        ### cost efficiency ###

        stored_energy_buffer_storage = metrics.calc_stored_thermal_energy(
            storage_volume=950,
            start_temperatures=[
                self.episode_df["HNHT.localState.fLowerTemperature"].iloc[0],
                self.episode_df["HNHT.localState.fMidTemperature"].iloc[0],
                self.episode_df["HNHT.localState.fUpperTemperature"].iloc[0],
            ],
            end_temperatures=[
                self.episode_df["HNHT.localState.fLowerTemperature"].iloc[-1],
                self.episode_df["HNHT.localState.fMidTemperature"].iloc[-1],
                self.episode_df["HNHT.localState.fUpperTemperature"].iloc[-1],
            ],
        )
        stored_energy_vsi_storage = metrics.calc_stored_thermal_energy(
            storage_volume=7000,
            start_temperatures=[
                self.episode_df["HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature"].iloc[0],
                self.episode_df["HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature"].iloc[0],
                self.episode_df["HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature"].iloc[0],
            ],
            end_temperatures=[
                self.episode_df["HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature"].iloc[-1],
                self.episode_df["HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature"].iloc[-1],
                self.episode_df["HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature"].iloc[-1],
            ],
        )

        stored_energy_total = stored_energy_buffer_storage + stored_energy_vsi_storage

        # thermal energy provided to production and building
        thermal_load_total = (
            (
                self.episode_df["HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fHeatFlowRate"]
                * sampling_time_in_hours
            ).sum()
            + (
                self.episode_df["HNHT.StaticHeatingSystem.WMZ350.sensorState.fHeatFlowRate"] * sampling_time_in_hours
            ).sum()
            + (
                self.episode_df["HNHT_HNLT.HeatExchanger1System.WMZ215.sensorState.fHeatFlowRate"]
                * sampling_time_in_hours
            ).sum()
        )

        cote = metrics.costs_of_thermal_energy(
            costs=total_costs, thermal_load=thermal_load_total, thermal_energy_stored=stored_energy_total
        )

        # calculate energy production in relation to consumption
        if energy_consumption_sum == 0:
            energy_efficiency = -1
        else:
            energy_efficiency = (thermal_load_total + stored_energy_total) / (energy_consumption_sum) * 100

        ### Temperature Requirements ###

        # the target temperature in the HNHT is 55°C for building mode and 70 for production mode
        target_temperature_series = np.where(self.episode_df["bProductionModeActivated"], 70, 55)
        rmse = metrics.rmse_heating_network(
            self.episode_df["HNHT.localState.fUpperTemperature"], target_temperature=target_temperature_series
        )

        exceeded_temperature_limits_abs = (
            self.episode_df["Strategy.hnhtControl.bAlgorithmPermission"] == 0
        ).sum() * sampling_time_in_hours  # in hours
        exceeded_temperature_limits_relative = (
            exceeded_temperature_limits_abs / episode_duration_in_hours * 100
        )  # in percent

        ### Switching and Runtime ###

        n_runtime_violation_chp1 = metrics.check_runtime_violation(
            self.episode_df["HNHT.CHP1System.CHP.bStatusOn"],
            hnht_only_system_data["chp1"]["min_runtime"]["value"],
            self.sampling_time,
        )
        n_runtime_violation_chp2 = metrics.check_runtime_violation(
            self.episode_df["HNHT.CHP2System.CHP.bStatusOn"],
            hnht_only_system_data["chp2"]["min_runtime"]["value"],
            self.sampling_time,
        )

        mean_runtime_chp1 = metrics.mean_runtime(self.episode_df["HNHT.CHP1System.CHP.bStatusOn"], self.sampling_time)
        mean_runtime_chp2 = metrics.mean_runtime(self.episode_df["HNHT.CHP2System.CHP.bStatusOn"], self.sampling_time)

        if mean_runtime_chp1 < 0 and mean_runtime_chp2 < 0:
            mean_runtime_chp = -1
        elif mean_runtime_chp1 < 0 and mean_runtime_chp2 > 0:
            mean_runtime_chp = mean_runtime_chp2
        elif mean_runtime_chp1 > 0 and mean_runtime_chp2 < 0:
            mean_runtime_chp = mean_runtime_chp1
        else:
            mean_runtime_chp = (mean_runtime_chp1 + mean_runtime_chp2) / 2

        ### define dict ###

        results_dict = {
            "energy_efficiency": {
                "energy_consumption_electrical": {"value": round(energy_consumption_electrical_sum, 2), "unit": "kWh"},
                "energy_consumption_gas": {"value": round(energy_consumption_gas_sum, 2), "unit": "kWh"},
                "energy_consumption_total": {"value": round(energy_consumption_sum, 2), "unit": "kWh"},
                "energy_thermal_load": {"value": round(thermal_load_total, 2), "unit": "kWh"},
                "energy_thermal_stored": {"value": round(stored_energy_total, 2), "unit": "kWh"},
                "energy_efficiency": {"value": round(energy_efficiency, 2), "unit": "%"},
            },
            "costs": {
                "costs_energy_electrical": {"value": round(energy_costs_electrical_sum, 2), "unit": "Euro"},
                "costs_energy_gas": {"value": round(energy_costs_gas_sum, 2), "unit": "Euro"},
                "costs_maintenance": {"value": round(maintenance_costs_sum, 2), "unit": "Euro"},
                "costs_total": {"value": round(total_costs, 2), "unit": "Euro"},
                "costs_of_thermal_energy": {"value": round(cote, 4), "unit": "Euro/kWh"},
            },
            "security_of_supply": {
                "exceeded_temperature_limits_abs": {
                    "value": round(exceeded_temperature_limits_abs, 2),
                    "unit": "hours",
                },
                "exceeded_temperature_limits_relative": {
                    "value": round(exceeded_temperature_limits_relative, 2),
                    "unit": "%",
                },
                "rmse": {"value": round(rmse, 2), "unit": "Kelvin"},
            },
            "wear_and_tear": {
                "n_chp1_runtime_violation": {"value": n_runtime_violation_chp1, "unit": "-"},
                "n_chp2_runtime_violation": {"value": n_runtime_violation_chp2, "unit": "-"},
                "chp1_mean_runtime": {"value": round(mean_runtime_chp1, 2), "unit": "hours"},
                "chp2_mean_runtime": {"value": round(mean_runtime_chp2, 2), "unit": "hours"},
                "chp_mean_runtime": {"value": round(mean_runtime_chp, 2), "unit": "hours"},
            },
        }

        with Path.open(Path(self.path_results) / save_name, "w") as f:
            json.dump(results_dict, f, indent=4, default=np_encoder)

        return results_dict

    def evaluate_hnht_only_sim2real_gap(self, save_name: Path, real_scenario_path: Path):
        # Simulation
        electrical_energy_sim = metrics.calculate_total_energy_consumption(
            self.episode_df["hnht_electricity_consumption"], self.sampling_time
        )

        gas_energy_sim = metrics.calculate_total_energy_consumption(
            self.episode_df["hnht_gas_consumption"], self.sampling_time
        )

        # Real
        episode_df_real = pd.read_csv(real_scenario_path, sep=";", decimal=",")
        electrical_energy_real = metrics.calculate_total_energy_consumption(
            episode_df_real["hnht_electricity_consumption"], self.sampling_time
        )

        gas_energy_real = metrics.calculate_total_energy_consumption(
            episode_df_real["hnht_gas_consumption"], self.sampling_time
        )

        # Simulation vs. Real
        electrical_energy_rel_error = metrics.sim2real_percentage_relative_error(
            electrical_energy_sim, electrical_energy_real
        )

        gas_energy_rel_error = metrics.sim2real_percentage_relative_error(gas_energy_sim, gas_energy_real)

        buffer_rmse = metrics.sim2real_rmse(
            self.episode_df[
                [
                    "HNHT.localState.fUpperTemperature",
                    "HNHT.localState.fMidTemperature",
                    "HNHT.localState.fLowerTemperature",
                ]
            ],
            episode_df_real[
                [
                    "HNHT.localState.fUpperTemperature",
                    "HNHT.localState.fMidTemperature",
                    "HNHT.localState.fLowerTemperature",
                ]
            ],
        )

        buffer_cvrmse = metrics.sim2real_cvrmse(
            self.episode_df[
                [
                    "HNHT.localState.fUpperTemperature",
                    "HNHT.localState.fMidTemperature",
                    "HNHT.localState.fLowerTemperature",
                ]
            ],
            episode_df_real[
                [
                    "HNHT.localState.fUpperTemperature",
                    "HNHT.localState.fMidTemperature",
                    "HNHT.localState.fLowerTemperature",
                ]
            ],
        )

        vsi_rmse = metrics.sim2real_rmse(
            self.episode_df[
                [
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature",
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature",
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature",
                ]
            ],
            episode_df_real[
                [
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature",
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature",
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature",
                ]
            ],
        )

        vsi_cvrmse = metrics.sim2real_cvrmse(
            self.episode_df[
                [
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature",
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature",
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature",
                ]
            ],
            episode_df_real[
                [
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature",
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature",
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature",
                ]
            ],
        )

        results_dict = {
            "energy_electrical": {
                "real": {"value": round(electrical_energy_real, 2), "unit": "kWh"},
                "sim": {"value": round(electrical_energy_sim, 2), "unit": "kWh"},
                "relative_error": {"value": round(electrical_energy_rel_error, 2), "unit": "%"},
            },
            "energy_gas": {
                "real": {"value": round(gas_energy_real, 2), "unit": "kWh"},
                "sim": {"value": round(gas_energy_sim, 2), "unit": "kWh"},
                "relative_error": {"value": round(gas_energy_rel_error, 2), "unit": "%"},
            },
            "buffer_storage_temperature": {
                "rmse": {"value": round(buffer_rmse, 2), "unit": "Kelvin"},
                "cvrmse": {"value": round(buffer_cvrmse, 2), "unit": "%"},
            },
            "vsi_storage_temperature": {
                "rmse": {"value": round(vsi_rmse, 2), "unit": "Kelvin"},
                "cvrmse": {"value": round(vsi_cvrmse, 2), "unit": "%"},
            },
        }

        with Path.open(Path(self.path_results) / save_name, "w") as f:
            json.dump(results_dict, f, indent=4, default=np_encoder)

        return results_dict
