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

        sampling_time_in_hours = self.sampling_time / SECONDS_PER_HOUR
        episode_duration_in_hours = self.episode_duration / SECONDS_PER_HOUR

        expected_steps = round(self.episode_duration / self.sampling_time)
        actual_rows = len(self.episode_df)
        episode_truncated = actual_rows < expected_steps

        hnht_only_system_data = self._load_system_data()
        energy_totals = self._calculate_energy_consumption_totals(sampling_time_in_hours)
        cost_totals = self._calculate_cost_totals(hnht_only_system_data)
        thermal_totals = self._calculate_thermal_energy_totals(sampling_time_in_hours, cost_totals["costs_total"])
        supply_security = self._calculate_supply_security(episode_duration_in_hours, sampling_time_in_hours)
        vsi_diag = self._calculate_vsi_diagnostics()
        runtime_metrics = self._calculate_runtime_metrics(hnht_only_system_data)

        evaluation_dict = self._build_episode_evaluation_dict(
            energy_totals=energy_totals,
            thermal_totals=thermal_totals,
            cost_totals=cost_totals,
            supply_security=supply_security,
            runtime_metrics=runtime_metrics,
            expected_steps=expected_steps,
            actual_rows=actual_rows,
            episode_truncated=episode_truncated,
            vsi_diag=vsi_diag,
        )

        self._save_dict_if_requested(evaluation_dict, save_name)
        return evaluation_dict

    def _load_system_data(self) -> dict:
        system_json = Path(__file__).resolve().parent.parent / "data" / "eta_hnht_only_system.json"
        with system_json.open("r") as file:
            return json.load(file)

    def _calculate_energy_consumption_totals(self, sampling_time_in_hours: float) -> dict[str, float]:
        electrical = float(round((self.episode_df["hnht_electricity_consumption"] * sampling_time_in_hours).sum(), 2))
        gas = float(round((self.episode_df["hnht_gas_consumption"] * sampling_time_in_hours).sum(), 2))
        return {
            "energy_consumption_electrical": electrical,
            "energy_consumption_gas": gas,
            "energy_consumption_total": electrical + gas,
        }

    def _calculate_electrical_cost_components(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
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
        return costs_el, remuneration_feed_in, remuneration_self_consumption

    def _calculate_cost_totals(self, hnht_only_system_data: dict) -> dict[str, float]:
        costs_el, remuneration_feed_in, remuneration_self_consumption = self._calculate_electrical_cost_components()

        costs_energy_electrical = float(
            costs_el.sum() + remuneration_feed_in.sum() + remuneration_self_consumption.sum()
        )
        costs_energy_gas = float(
            metrics.calcuate_energy_costs(
                self.episode_df["hnht_gas_consumption"],
                self.episode_df["price_gas_00h"],
                sampling_time=self.sampling_time,
            )
        )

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

        costs_maintenance = float(chp1_operational_costs + chp2_operational_costs)
        costs_total = costs_energy_electrical + costs_energy_gas + costs_maintenance

        return {
            "costs_energy_electrical": costs_energy_electrical,
            "costs_energy_gas": costs_energy_gas,
            "costs_maintenance": costs_maintenance,
            "costs_total": costs_total,
        }

    def _calculate_thermal_energy_totals(self, sampling_time_in_hours: float, total_costs: float) -> dict[str, float]:
        thermal_energy_produced = float(
            (self.episode_df["HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate"] * sampling_time_in_hours).sum()
            + (self.episode_df["HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate"] * sampling_time_in_hours).sum()
            + (
                self.episode_df["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate"] * sampling_time_in_hours
            ).sum()
        )

        thermal_energy_consumed = float(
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

        thermal_energy_stored = thermal_energy_produced - thermal_energy_consumed
        costs_of_thermal_energy = float(
            metrics.costs_of_thermal_energy(costs=total_costs, thermal_energy_produced=thermal_energy_produced)
        )
        return {
            "energy_thermal_produced": thermal_energy_produced,
            "energy_thermal_consumed": thermal_energy_consumed,
            "energy_thermal_stored": thermal_energy_stored,
            "costs_of_thermal_energy": costs_of_thermal_energy,
        }

    def _calculate_supply_security(
        self, episode_duration_in_hours: float, sampling_time_in_hours: float
    ) -> dict[str, float]:
        target_temperature_series = np.where(self.episode_df["bProductionModeActivated"], 70, 55)
        rmse = float(
            metrics.rmse_heating_network(
                self.episode_df["HNHT_localState_fUpperTemperature"],
                target_temperature=target_temperature_series,
            )
        )

        exceeded_abs = float(
            (self.episode_df["Strategy_localState_bAlgorithmPermission_HNHT"] == 0).sum() * sampling_time_in_hours
        )
        exceeded_rel = float(exceeded_abs / episode_duration_in_hours * 100)
        return {
            "exceeded_temperature_limits_abs": exceeded_abs,
            "exceeded_temperature_limits_relative": exceeded_rel,
            "rmse": rmse,
        }

    def _calculate_vsi_diagnostics(self) -> dict[str, float]:
        n_steps = len(self.episode_df)
        col_vsi_on = "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"
        col_vsi_loading = "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"

        if n_steps > 0 and col_vsi_on in self.episode_df.columns:
            vsi_cmd_on_rate = float((self.episode_df[col_vsi_on] > 0.5).sum() / n_steps)
        else:
            vsi_cmd_on_rate = -1.0

        if n_steps > 0 and col_vsi_loading in self.episode_df.columns:
            vsi_cmd_charge_rate = float((self.episode_df[col_vsi_loading] > 0.5).sum() / n_steps)
        else:
            vsi_cmd_charge_rate = -1.0

        return {"vsi_cmd_on_rate": vsi_cmd_on_rate, "vsi_cmd_charge_rate": vsi_cmd_charge_rate}

    def _calculate_runtime_metrics(self, hnht_only_system_data: dict) -> dict[str, float]:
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

        mean_runtime_chp1 = float(
            metrics.mean_runtime(self.episode_df["HNHT_CHP1System_CHP_bStatusOn"], self.sampling_time)
        )
        mean_runtime_chp2 = float(
            metrics.mean_runtime(self.episode_df["HNHT_CHP2System_CHP_bStatusOn"], self.sampling_time)
        )
        valid_runtimes = [runtime for runtime in (mean_runtime_chp1, mean_runtime_chp2) if runtime > 0]
        mean_runtime_chp = float(np.mean(valid_runtimes)) if valid_runtimes else -1.0

        return {
            "n_chp1_runtime_violation": int(n_runtime_violation_chp1),
            "n_chp2_runtime_violation": int(n_runtime_violation_chp2),
            "chp1_mean_runtime": mean_runtime_chp1,
            "chp2_mean_runtime": mean_runtime_chp2,
            "chp_mean_runtime": mean_runtime_chp,
        }

    def _build_episode_evaluation_dict(
        self,
        *,
        energy_totals: dict[str, float],
        thermal_totals: dict[str, float],
        cost_totals: dict[str, float],
        supply_security: dict[str, float],
        runtime_metrics: dict[str, float],
        expected_steps: int,
        actual_rows: int,
        episode_truncated: bool,
        vsi_diag: dict[str, float],
    ) -> dict:
        energy_efficiency = (
            -1.0
            if energy_totals["energy_consumption_total"] == 0
            else thermal_totals["energy_thermal_produced"] / energy_totals["energy_consumption_total"] * 100
        )

        return {
            "energy_efficiency": {
                "energy_consumption_electrical": {
                    "value": float(round(energy_totals["energy_consumption_electrical"], 2)),
                    "unit": "kWh",
                },
                "energy_consumption_gas": {
                    "value": float(round(energy_totals["energy_consumption_gas"], 2)),
                    "unit": "kWh",
                },
                "energy_consumption_total": {
                    "value": float(round(energy_totals["energy_consumption_total"], 2)),
                    "unit": "kWh",
                },
                "energy_thermal_produced": {
                    "value": float(round(thermal_totals["energy_thermal_produced"], 2)),
                    "unit": "kWh",
                },
                "energy_thermal_consumed": {
                    "value": float(round(thermal_totals["energy_thermal_consumed"], 2)),
                    "unit": "kWh",
                },
                "energy_thermal_stored": {
                    "value": float(round(thermal_totals["energy_thermal_stored"], 2)),
                    "unit": "kWh",
                },
                "energy_efficiency": {"value": float(round(energy_efficiency, 2)), "unit": "%"},
            },
            "costs": {
                "costs_energy_electrical": {
                    "value": float(round(cost_totals["costs_energy_electrical"], 2)),
                    "unit": "Euro",
                },
                "costs_energy_gas": {"value": float(round(cost_totals["costs_energy_gas"], 2)), "unit": "Euro"},
                "costs_maintenance": {"value": float(round(cost_totals["costs_maintenance"], 2)), "unit": "Euro"},
                "costs_total": {"value": float(round(cost_totals["costs_total"], 2)), "unit": "Euro"},
                "costs_of_thermal_energy": {
                    "value": float(round(thermal_totals["costs_of_thermal_energy"], 4)),
                    "unit": "Euro/kWh",
                },
            },
            "security_of_supply": {
                "exceeded_temperature_limits_abs": {
                    "value": float(round(supply_security["exceeded_temperature_limits_abs"], 2)),
                    "unit": "hours",
                },
                "exceeded_temperature_limits_relative": {
                    "value": float(round(supply_security["exceeded_temperature_limits_relative"], 2)),
                    "unit": "%",
                },
                "rmse": {"value": float(round(supply_security["rmse"], 2)), "unit": "Kelvin"},
            },
            "wear_and_tear": {
                "n_chp1_runtime_violation": {"value": int(runtime_metrics["n_chp1_runtime_violation"]), "unit": "-"},
                "n_chp2_runtime_violation": {"value": int(runtime_metrics["n_chp2_runtime_violation"]), "unit": "-"},
                "chp1_mean_runtime": {"value": float(round(runtime_metrics["chp1_mean_runtime"], 2)), "unit": "hours"},
                "chp2_mean_runtime": {"value": float(round(runtime_metrics["chp2_mean_runtime"], 2)), "unit": "hours"},
                "chp_mean_runtime": {"value": float(round(runtime_metrics["chp_mean_runtime"], 2)), "unit": "hours"},
            },
            "episode_completeness": {
                "expected_steps": {"value": int(expected_steps), "unit": "-"},
                "actual_rows": {"value": int(actual_rows), "unit": "-"},
                "truncated": {"value": bool(episode_truncated), "unit": "-"},
            },
            "vsi_diagnostics": {
                "vsi_cmd_on_rate": {"value": float(round(vsi_diag["vsi_cmd_on_rate"], 4)), "unit": "-"},
                "vsi_cmd_charge_rate": {"value": float(round(vsi_diag["vsi_cmd_charge_rate"], 4)), "unit": "-"},
            },
        }

    def _save_dict_if_requested(self, result_dict: dict, save_name: Path | None) -> None:
        if save_name is None:
            return
        if self.path_results is None:
            raise ValueError("path_results is None, cannot save evaluation dict to file.")
        with Path.open(Path(self.path_results) / save_name, "w") as f:
            json.dump(result_dict, f, indent=4, default=np_encoder)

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
