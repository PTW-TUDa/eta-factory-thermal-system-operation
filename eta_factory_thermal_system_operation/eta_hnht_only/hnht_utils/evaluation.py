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


SECONDS_PER_HOUR = 3600


class EpisodeEvaluator:
    def __init__(
        self,
        path_results: Path | None,
        episode_df: pd.DataFrame,
        sampling_time: float,
        episode_duration: float,
    ) -> None:
        self.path_results = path_results
        self.episode_df = episode_df
        self.sampling_time = sampling_time
        self.episode_duration = episode_duration

        self.evaluation_dict = None
        self.sim2real_gap_dict = None

    @staticmethod
    def calc_energy_costs(
        sampling_time: float,
        p_chp: float,
        p_hnht: float,
        p_eta_without_hnht: float,
        c_el_price: float,
        c_feed_in_tariff: float,
        c_self_consumption_remuneration: float,
    ) -> tuple[float, float, float]:
        """
        Calculate electricity costs and CHP remunerations for one timestep.

        Parameters
        ----------
        sampling_time : float
            Length of the timestep in seconds.
        p_chp : float
            CHP electric power generation in kW.
            Expected as negative generation value.
        p_hnht : float
            Net electric power of the HNHT system in kW.
            Consumption is positive, generation is negative.
        p_eta_without_hnht : float
            Electric power of the factory without HNHT in kW.
            Consumption is positive, generation is negative.
        c_el_price : float
            Electricity price in €/kWh.
        c_feed_in_tariff : float
            Feed-in tariff in €/kWh.
        c_self_consumption_remuneration : float
            Remuneration for CHP self-consumed electricity in €/kWh.

        Returns
        -------
        tuple[float, float, float]
            costs_el : float
                Electricity costs in € for the timestep.
                Positive for grid purchase, negative for electricity generation valued
                with the electricity price.
            remuneration_feed_in : float
                Feed-in remuneration in € for the timestep.
                Returned as a negative value.
            remuneration_self_consumption : float
                CHP self-consumption remuneration in € for the timestep.
                Returned as a negative value.

        Notes
        -----
        Sign convention:
        - Electric consumption > 0
        - Electric generation < 0
        - Costs are positive
        - Remunerations are negative
        - p_chp is always < 0
        """
        p_eta = p_hnht + p_eta_without_hnht
        sampling_time_in_hours = sampling_time / SECONDS_PER_HOUR

        costs_el = 0
        remuneration_feed_in = 0
        remuneration_self_consumption = 0

        if p_hnht >= 0:
            # electricity purchased for HNHT
            costs_el = p_hnht * c_el_price * sampling_time_in_hours

        else:
            # HNHT electricity that offsets factory demand
            hnht_self_consumption = min(-p_hnht, max(p_eta_without_hnht, 0))

            costs_el = -hnht_self_consumption * c_el_price * sampling_time_in_hours

        # remuneration for self consumption of chp el production only for other consumers without chp
        # p_chp always < 0
        p_eta_without_chp = p_eta - p_chp  # should always be positive as chp are only producers
        chp_self_consumption = min(-p_chp, max(p_eta_without_chp, 0))
        remuneration_self_consumption = -chp_self_consumption * c_self_consumption_remuneration * sampling_time_in_hours

        # feed in remuneration only when p_eta < 0
        remuneration_feed_in = min(0, p_eta) * c_feed_in_tariff * sampling_time_in_hours

        return costs_el, remuneration_feed_in, remuneration_self_consumption

    def evaluate_hnht_only_episode(self, save_name: Path | None = None) -> dict:
        """
        Evaluates an HNHT only episode with relevant performance metrics based on the episode dataframe and returns
        the results in json format.

        If no save_name is provided, the evaluation dict is not saved to a file.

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

        """
        Self-Consumption:
            Reward self-consumption by chp operation with 0.04 €/kWh
        Feed-in:
            Reward feed-in (on overall factory level) with feed-in tariff
        Electricity costs:
            As HNHT operation will reduce electricity costs of factory, reward with el. price for hnht generation.
            But only the part, which is not fed into the grid.

            If chp are not running, but consumption by e.g. VSI pumps, calculate costs with el. price.

        Info: hnht_electricity_consumption is < 0 if chp are running as we have el. energy production
        """

        costs_el = np.zeros(len(self.episode_df))
        remuneration_feed_in = np.zeros(len(self.episode_df))
        remuneration_self_consumption = np.zeros(len(self.episode_df))

        for i in range(len(self.episode_df)):
            costs_el[i], remuneration_feed_in[i], remuneration_self_consumption[i] = EpisodeEvaluator.calc_energy_costs(
                sampling_time=self.sampling_time,
                p_chp=(
                    self.episode_df["HNHT_CHP1System_P_el"].iloc[i] + self.episode_df["HNHT_CHP2System_P_el"].iloc[i]
                ),
                p_hnht=self.episode_df["hnht_electricity_consumption"].iloc[i],
                p_eta_without_hnht=self.episode_df["eta_without_hnht_electric_power"].iloc[i],
                c_el_price=self.episode_df["price_electricity_00h"].iloc[i],
                c_feed_in_tariff=self.episode_df["feed_in_tariff"].iloc[i],
                c_self_consumption_remuneration=self.episode_df["chp_remuneration_self_consumption"].iloc[i],
            )

        energy_costs_electrical_sum = (
            costs_el.sum() + remuneration_feed_in.sum() + remuneration_self_consumption.sum()
        )  # [€]

        energy_costs_gas_sum = metrics.calcuate_energy_costs(
            self.episode_df["hnht_gas_consumption"], self.episode_df["price_gas_00h"], sampling_time=self.sampling_time
        )

        energy_costs_sum = energy_costs_electrical_sum + energy_costs_gas_sum  # [€]

        chp1_operational_costs = metrics.calculate_operational_costs(
            self.episode_df["HNHT_CHP1System_CHP_bStatusOn"],
            hnht_only_system_data["chp1"]["maintenance_costs"]["value"],
            self.sampling_time,
        )
        chp2_operational_costs = metrics.calculate_operational_costs(
            self.episode_df["HNHT_CHP2System_CHP_bStatusOn"],
            hnht_only_system_data["chp2"]["maintenance_costs"]["value"],
            self.sampling_time,
        )

        maintenance_costs_sum = chp1_operational_costs + chp2_operational_costs  # [€]

        total_costs = energy_costs_sum + maintenance_costs_sum

        ### cost efficiency ###

        # thermal energy production
        thermal_energy_production_total = (
            (self.episode_df["HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate"] * sampling_time_in_hours).sum()
            + (self.episode_df["HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate"] * sampling_time_in_hours).sum()
            + (
                self.episode_df["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate"] * sampling_time_in_hours
            ).sum()
        )

        # thermal energy provided to production and building
        thermal_energy_consumption_total = (
            (
                self.episode_df["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate"]
                * sampling_time_in_hours
            ).sum()
            + (
                self.episode_df["HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate"] * sampling_time_in_hours
            ).sum()
            + (
                self.episode_df["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"]
                * sampling_time_in_hours
            ).sum()
        )

        stored_energy_total = thermal_energy_production_total - thermal_energy_consumption_total

        cote = metrics.costs_of_thermal_energy(
            costs=total_costs, thermal_energy_produced=thermal_energy_production_total
        )

        # calculate energy production in relation to consumption
        if energy_consumption_sum == 0:
            energy_efficiency = -1
        else:
            energy_efficiency = (thermal_energy_production_total) / (energy_consumption_sum) * 100

        ### Temperature Requirements ###

        # the target temperature in the HNHT is 55°C for building mode and 70 for production mode
        target_temperature_series = np.where(self.episode_df["bProductionModeActivated"], 70, 55)
        rmse = metrics.rmse_heating_network(
            self.episode_df["HNHT_localState_fUpperTemperature"], target_temperature=target_temperature_series
        )

        exceeded_temperature_limits_abs = (
            self.episode_df["Strategy_localState_bAlgorithmPermission_HNHT"] == 0
        ).sum() * sampling_time_in_hours  # in hours
        exceeded_temperature_limits_relative = (
            exceeded_temperature_limits_abs / episode_duration_in_hours * 100
        )  # in percent

        ### Switching and Runtime ###

        n_runtime_violation_chp1 = metrics.check_runtime_violation(
            self.episode_df["HNHT_CHP1System_CHP_bStatusOn"],
            hnht_only_system_data["chp1"]["min_runtime"]["value"],
            self.sampling_time,
        )
        n_runtime_violation_chp2 = metrics.check_runtime_violation(
            self.episode_df["HNHT_CHP2System_CHP_bStatusOn"],
            hnht_only_system_data["chp2"]["min_runtime"]["value"],
            self.sampling_time,
        )

        mean_runtime_chp1 = metrics.mean_runtime(self.episode_df["HNHT_CHP1System_CHP_bStatusOn"], self.sampling_time)
        mean_runtime_chp2 = metrics.mean_runtime(self.episode_df["HNHT_CHP2System_CHP_bStatusOn"], self.sampling_time)

        if mean_runtime_chp1 < 0 and mean_runtime_chp2 < 0:
            mean_runtime_chp = -1
        elif mean_runtime_chp1 < 0 and mean_runtime_chp2 > 0:
            mean_runtime_chp = mean_runtime_chp2
        elif mean_runtime_chp1 > 0 and mean_runtime_chp2 < 0:
            mean_runtime_chp = mean_runtime_chp1
        else:
            mean_runtime_chp = (mean_runtime_chp1 + mean_runtime_chp2) / 2

        ### define dict ###

        evaluation_dict = {
            "energy_efficiency": {
                "energy_consumption_electrical": {
                    "value": float(round(energy_consumption_electrical_sum, 2)),
                    "unit": "kWh",
                },
                "energy_consumption_gas": {"value": float(round(energy_consumption_gas_sum, 2)), "unit": "kWh"},
                "energy_consumption_total": {"value": float(round(energy_consumption_sum, 2)), "unit": "kWh"},
                "energy_thermal_produced": {"value": float(round(thermal_energy_production_total, 2)), "unit": "kWh"},
                "energy_thermal_consumed": {"value": float(round(thermal_energy_consumption_total, 2)), "unit": "kWh"},
                "energy_thermal_stored": {"value": float(round(stored_energy_total, 2)), "unit": "kWh"},
                "energy_efficiency": {"value": float(round(energy_efficiency, 2)), "unit": "%"},
            },
            "costs": {
                "costs_energy_electrical": {"value": float(round(energy_costs_electrical_sum, 2)), "unit": "Euro"},
                "costs_energy_gas": {"value": float(round(energy_costs_gas_sum, 2)), "unit": "Euro"},
                "costs_maintenance": {"value": float(round(maintenance_costs_sum, 2)), "unit": "Euro"},
                "costs_total": {"value": float(round(total_costs, 2)), "unit": "Euro"},
                "costs_of_thermal_energy": {"value": float(round(cote, 4)), "unit": "Euro/kWh"},
            },
            "security_of_supply": {
                "exceeded_temperature_limits_abs": {
                    "value": float(round(exceeded_temperature_limits_abs, 2)),
                    "unit": "hours",
                },
                "exceeded_temperature_limits_relative": {
                    "value": float(round(exceeded_temperature_limits_relative, 2)),
                    "unit": "%",
                },
                "rmse": {"value": float(round(rmse, 2)), "unit": "Kelvin"},
            },
            "wear_and_tear": {
                "n_chp1_runtime_violation": {"value": int(n_runtime_violation_chp1), "unit": "-"},
                "n_chp2_runtime_violation": {"value": int(n_runtime_violation_chp2), "unit": "-"},
                "chp1_mean_runtime": {"value": float(round(mean_runtime_chp1, 2)), "unit": "hours"},
                "chp2_mean_runtime": {"value": float(round(mean_runtime_chp2, 2)), "unit": "hours"},
                "chp_mean_runtime": {"value": float(round(mean_runtime_chp, 2)), "unit": "hours"},
            },
        }

        if save_name is not None:
            if self.path_results is None:
                raise ValueError("path_results is None, cannot save evaluation dict to file.")
            with Path.open(Path(self.path_results) / save_name, "w") as f:
                json.dump(evaluation_dict, f, indent=4, default=np_encoder)

        return evaluation_dict

    def evaluate_hnht_only_sim2real_gap(self, real_scenario_path: Path, save_name: Path | None = None) -> dict:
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
                    "HNHT_localState_fUpperTemperature",
                    "HNHT_localState_fMidTemperature",
                    "HNHT_localState_fLowerTemperature",
                ]
            ],
            episode_df_real[
                [
                    "HNHT_localState_fUpperTemperature",
                    "HNHT_localState_fMidTemperature",
                    "HNHT_localState_fLowerTemperature",
                ]
            ],
        )

        buffer_cvrmse = metrics.sim2real_cvrmse(
            self.episode_df[
                [
                    "HNHT_localState_fUpperTemperature",
                    "HNHT_localState_fMidTemperature",
                    "HNHT_localState_fLowerTemperature",
                ]
            ],
            episode_df_real[
                [
                    "HNHT_localState_fUpperTemperature",
                    "HNHT_localState_fMidTemperature",
                    "HNHT_localState_fLowerTemperature",
                ]
            ],
        )

        vsi_rmse = metrics.sim2real_rmse(
            self.episode_df[
                [
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature",
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",
                ]
            ],
            episode_df_real[
                [
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature",
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",
                ]
            ],
        )

        vsi_cvrmse = metrics.sim2real_cvrmse(
            self.episode_df[
                [
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature",
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",
                ]
            ],
            episode_df_real[
                [
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature",
                    "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",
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

        if save_name is not None:
            if self.path_results is None:
                raise ValueError("path_results is None, cannot save evaluation dict to file.")
            with Path.open(Path(self.path_results) / save_name, "w") as f:
                json.dump(results_dict, f, indent=4, default=np_encoder)

        return results_dict
