from __future__ import annotations

import csv
import time
from datetime import timedelta
from logging import getLogger
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from eta_ctrl.agents import MpcAgent
from pyomo.environ import Var
from pyomo.opt import TerminationCondition

if TYPE_CHECKING:
    from typing import Any

log = getLogger(__name__)

WATER_SPECIFIC_HEAT_CAPACITY_KJ_PER_KG_K = 4.181
WATER_DENSITY_KG_PER_M3 = 988.0
MIN_VSI_TEMPERATURE_DIFFERENCE_K = 1.0


def calculate_vsi_volume_flow_m3_per_h(
    q_th_vsi_kw: float,
    lower_temperature: float,
    upper_temperature: float,
    hnht_temperature: float,
) -> float:
    """Convert signed VSI heat flow to signed volume flow."""
    temperature_difference = abs((lower_temperature + upper_temperature) / 2.0 - hnht_temperature)
    if q_th_vsi_kw == 0.0 or temperature_difference < MIN_VSI_TEMPERATURE_DIFFERENCE_K:
        return 0.0
    return (
        q_th_vsi_kw
        * 3600.0
        / (2.0 * temperature_difference * WATER_SPECIFIC_HEAT_CAPACITY_KJ_PER_KG_K * WATER_DENSITY_KG_PER_M3)
    )


"""
Important!

eta_ctrl might not handle the TerminationCondition "MaxTimeLimit" of gurobi correctly
and terminate even if a solution is found. An additional catch of this case might be needed
"""


class HnhtMpcAgent(MpcAgent):
    def __init__(
        self,
        **kwargs: Any,
    ) -> None:
        env = kwargs["env"]
        scenario_manager = env.get_attr("scenario_manager", 0)[0]
        # add target temperature of the HNHT to the dataframe
        scenario_df = self._prepare_mpc_scenario_data(scenario_manager.scenarios)
        scenario_manager.scenarios = scenario_df
        # set scenario time begin
        scenario_time_begin = scenario_manager.start_time
        # set model parameters
        model_parameters = kwargs.pop("model_parameters", {}) or {}
        model_parameters["scenario_data"] = scenario_df
        model_parameters["scenario_time_begin"] = scenario_time_begin
        # initialize instance attributes
        self.scenario_df = scenario_df
        self.scenario_manager = scenario_manager
        self.scenario_time_begin = scenario_time_begin
        self.env = env

        super().__init__(model_parameters=model_parameters, **kwargs)

    def predict(
        self,
        observation: np.ndarray | dict[str, np.ndarray],
        state: tuple[np.ndarray, ...] | None = None,
        episode_start: np.ndarray | None = None,
        deterministic: bool = True,
    ) -> tuple[np.ndarray, tuple[np.ndarray, ...] | None]:
        """
        This function predicts the optimal actions for the HNHT.
        It is also used to work with the observations from the environment.

        Input:
            observation: observations of the environment
            state: state of the environment
            episode_start: starting time of the episode

        Output:
            updated_action: actions send to the environment for the next time step
            state: new state of the environment
        """

        # catch average temperatures exceeding the models limits, such that it is solvable
        avg_temp = (
            observation["HNHT_localState_fLowerTemperature"]
            + observation["HNHT_localState_fMidTemperature"]
            + observation["HNHT_localState_fUpperTemperature"]
        ) / 3
        if avg_temp > 85:
            observation["T_HNHT_obs"][0][0] = 85
        elif avg_temp < 45:
            observation["T_HNHT_obs"][0][0] = 45
        else:
            observation["T_HNHT_obs"][0][0] = avg_temp

        # calculate average temperature of VSI storage
        observation["T_VSI_obs"][0][0] = (
            observation["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"][0][0]
            + observation["HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature"][0][0]
            + observation["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"][0][0]
        ) / 3

        # Bound heat flow of CB
        observation["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate"][0][0] = np.clip(
            float(observation["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate"][0][0]), 0.0, 23.7
        )
        # handling of indexed observations, such that the model gets the correct values
        # from the scenario
        n_steps = self.env.envs[0].n_steps

        t_env_array = np.array([], dtype=float)
        price_gas_array = np.array([], dtype=float)
        consumption_array = np.array([], dtype=float)
        price_el_array = np.array([], dtype=float)
        bproductionmodeactivated_array = np.array([], dtype=float)
        target_temp_array = np.array([], dtype=float)

        for t in self.concrete_model.t._values:
            t_env_array = np.append(
                t_env_array,
                self.scenario_manager.scenarios.loc[
                    self.scenario_time_begin + timedelta(seconds=t + n_steps * self.scenario_manager.resample_time)
                ]["t_amb"],
            )
            price_gas_array = np.append(
                price_gas_array,
                self.scenario_manager.scenarios.loc[
                    self.scenario_time_begin + timedelta(seconds=t + n_steps * self.scenario_manager.resample_time)
                ]["price_gas"],
            )
            consumption_array = np.append(
                consumption_array,
                self.scenario_manager.scenarios.loc[
                    self.scenario_time_begin + timedelta(seconds=t + n_steps * self.scenario_manager.resample_time)
                ]["consumption"],
            )
            price_el_array = np.append(
                price_el_array,
                self.scenario_manager.scenarios.loc[
                    self.scenario_time_begin + timedelta(seconds=t + n_steps * self.scenario_manager.resample_time)
                ]["price_el"],
            )
            bproductionmodeactivated_array = np.append(
                bproductionmodeactivated_array,
                self.scenario_manager.scenarios.loc[
                    self.scenario_time_begin + timedelta(seconds=t + n_steps * self.scenario_manager.resample_time)
                ]["bproductionmodeactivated"],
            )
            target_temp_array = np.append(
                target_temp_array,
                self.scenario_manager.scenarios.loc[
                    self.scenario_time_begin + timedelta(seconds=t + n_steps * self.scenario_manager.resample_time)
                ]["target_temp"],
            )

        observation["t_env"] = np.array([t_env_array], dtype=np.float32)
        observation["price_gas"] = np.array([price_gas_array], dtype=np.float32)
        observation["consumption"] = np.array([consumption_array], dtype=np.float32)
        observation["price_el"] = np.array([price_el_array], dtype=np.float32)
        observation["productionmode"] = np.array([bproductionmodeactivated_array], dtype=np.float32)
        observation["target_temp"] = np.array([target_temp_array], dtype=np.float32)

        # min runtime handling of CHPs
        # min runtime of CHP of 3h in seconds
        min_runtime_seconds = 10800
        # calculate remaining runtime and ensure, that CHPs run long enough
        chp1_runtime_seconds = float(observation["HNHT_CHP1System_CHP_runtime"][0][0]) * 3600.0
        chp2_runtime_seconds = float(observation["HNHT_CHP2System_CHP_runtime"][0][0]) * 3600.0
        remaining_chp1 = max(0.0, min_runtime_seconds - chp1_runtime_seconds)
        remaining_chp2 = max(0.0, min_runtime_seconds - chp2_runtime_seconds)
        for t in self.concrete_model.t:
            self.concrete_model.must_run_initial_chp1[t] = (
                1 if observation["HNHT_CHP1System_CHP_bStatusOn"][0][0] == 1 and t < remaining_chp1 else 0
            )
            self.concrete_model.must_run_initial_chp2[t] = (
                1 if observation["HNHT_CHP2System_CHP_bStatusOn"][0][0] == 1 and t < remaining_chp2 else 0
            )

        # predict the actions based on the observations
        action_array, state = super().predict(observation=observation)

        # update action as the environment needs the target temperature of the CB not the heat flow
        # Q = V*c_p*Delta T*rho --> give back target_temp for cb
        updated_action = action_array
        # check if flow is big enough and if cb is running to do this calc
        if (
            action_array[0][2] > 0
            and observation["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fVolumeFlowRate"] >= 0.01
        ):
            target_temp_cb = (
                action_array[0][4]
                / ((observation["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fVolumeFlowRate"] / 3600) * 4180)
                + observation["HNHT_CondensingBoilerSystem_WMZ331_sensorState_sensorState_fReturnTemperature"]
            )
        else:
            target_temp_cb = np.full_like(action_array[0][4], 60.0)

        updated_action[0][4] = target_temp_cb
        log.info("Updated action 'target_temp_cb' value: %s °C", np.asarray(target_temp_cb).item())

        # Convert the signed VSI heat-flow request from kW (kJ/s) to m³/h.
        # Direction comes exclusively from q_th_VSI: negative means charging.
        lower_temperature = float(observation["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"][0][0])
        upper_temperature = float(observation["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"][0][0])
        hnht_temperature = float(observation["T_HNHT_obs"][0][0])
        vsi_temperature_difference = abs((lower_temperature + upper_temperature) / 2.0 - hnht_temperature)
        q_th_vsi_kw = float(action_array[0][3])
        vsi_volume_flow_m3_per_h = calculate_vsi_volume_flow_m3_per_h(
            q_th_vsi_kw,
            lower_temperature,
            upper_temperature,
            hnht_temperature,
        )
        if q_th_vsi_kw != 0.0 and vsi_temperature_difference < MIN_VSI_TEMPERATURE_DIFFERENCE_K:
            log.warning(
                "Cannot convert q_th_VSI=%s kW because the VSI/HNHT temperature difference is below 1 K; "
                "commanding VSI off.",
                q_th_vsi_kw,
            )
        updated_action[0][3] = vsi_volume_flow_m3_per_h
        log.info("Updated action 'vsi_volume_flow' value: %s m³/h", vsi_volume_flow_m3_per_h)

        if type(self.env.envs[0]).__name__ == "HeatingNetworkHighTemperatureLive":
            self.env.envs[0].action_space_map.include_sim_only_actions = False
        else:
            self.env.envs[0].action_space_map.include_sim_only_actions = True

        return updated_action, state

    @staticmethod
    def _prepare_mpc_scenario_data(scenario_df: pd.DataFrame) -> pd.DataFrame:
        """Validate scenario data and add columns required by the MPC model."""

        required_source_columns = {
            "electricity_price_euro_per_kWh",
            "gas_price_euro_per_kWh",
            "central_machine_heating_thermal_load",
            "static_heating_thermal_load",
            "hex1_thermal_load",
            "bproductionmodeactivated",
        }
        # Raise error if columns are missing
        missing_columns = required_source_columns.difference(scenario_df.columns)
        if missing_columns:
            missing_columns_str = ", ".join(sorted(missing_columns))
            raise ValueError(
                "Cannot calculate MPC scenario columns because the following "
                f"source columns are missing: {missing_columns_str}"
            )

        # Prepare new scenario columns needed for MPC
        prepared_df = scenario_df.copy()
        prepared_df["target_temp"] = np.where(
            prepared_df["bproductionmodeactivated"] == 1,
            68.0,
            54.0,
        )
        prepared_df["price_el"] = prepared_df["electricity_price_euro_per_kWh"] / 3600
        prepared_df["price_gas"] = prepared_df["gas_price_euro_per_kWh"] / 3600
        prepared_df["consumption"] = -(
            prepared_df["central_machine_heating_thermal_load"]
            + prepared_df["static_heating_thermal_load"]
            + prepared_df["hex1_thermal_load"]
        )
        return prepared_df

    # Function needed as long as the MaxTimeLimit is not caught by eta_ctrl
    def handle_solve_failed(self, result: Any) -> None:
        termination = result.solver.termination_condition

        if termination == TerminationCondition.maxTimeLimit:
            solver_model = getattr(self.solver, "_solver_model", None)
            solution_count = getattr(solver_model, "SolCount", 0)

            if solution_count > 0:
                self.solver.load_vars()
                log.warning(
                    "Gurobi terminated because of MaxTimeLimit; continuing with best solution from %s found solutions.",
                    solution_count,
                )
                return

        super().handle_solve_failed(result)

    # Solve for measuring the solving time of the runs
    def solve(self):
        start = time.perf_counter()
        status = "success"
        gurobi_solving_time = termination = solution_count = obj_bound = node_count = iteration_count = obj_val = (
            mip_gap
        ) = None
        try:
            self._sanitize_initial_state()
            self._prepare_partial_warmstart()
            model = super().solve()
            solver_model = getattr(self.solver, "_solver_model", None)
            if solver_model is not None:
                gurobi_solving_time = getattr(solver_model, "Runtime", None)
                termination = getattr(solver_model, "Status", None)
                solution_count = getattr(solver_model, "SolCount", 0)
                obj_bound = getattr(solver_model, "ObjBound", None)
                node_count = getattr(solver_model, "NodeCount", None)
                iteration_count = getattr(solver_model, "IterCount", None)
                if solution_count > 0:
                    obj_val = getattr(solver_model, "ObjVal", None)
                    mip_gap = getattr(solver_model, "MIPGap", None)
            return model
        except Exception:
            status = "failed"
            raise
        finally:
            solving_time = time.perf_counter() - start
            self._append_solving_time(
                solving_time=solving_time,
                gurobi_solving_time=gurobi_solving_time,
                termination=(str(termination) if termination is not None else None),
                status=status,
                obj_val=obj_val,
                obj_bound=obj_bound,
                mip_gap=mip_gap,
                node_count=node_count,
                iteration_count=iteration_count,
            )

    def _append_solving_time(
        self,
        solving_time: float,
        gurobi_solving_time: float | None,
        termination: int | None,
        status: str,
        obj_val: float | None,
        obj_bound: float | None,
        mip_gap: float | None,
        node_count: float | None,
        iteration_count: float | None,
    ) -> None:
        results_path = Path(self.env.get_attr("series_results_path", 0)[0])
        results_path.mkdir(parents=True, exist_ok=True)
        run_name = self.env.get_attr("config_run", 0)[0].name
        csv_path = results_path / f"{run_name}_mpc_solving_times.csv"
        file_exists = csv_path.exists()
        environment_step = self.env.get_attr("n_steps", 0)[0]
        fieldnames = [
            "mpc_run",
            "solving_time_seconds",
            "gurobi_solving_time_seconds",
            "termination_condition",
            "status",
            "objective_value",
            "objective_bound",
            "mip_gap",
            "node_count",
            "iteration_count",
        ]
        with csv_path.open(mode="a", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=fieldnames,
            )
            if not file_exists:
                writer.writeheader()
            writer.writerow(
                {
                    "mpc_run": environment_step + 1,
                    "solving_time_seconds": solving_time,
                    "gurobi_solving_time_seconds": gurobi_solving_time,
                    "termination_condition": termination,
                    "status": status,
                    "objective_value": obj_val,
                    "objective_bound": obj_bound,
                    "mip_gap": mip_gap,
                    "node_count": node_count,
                    "iteration_count": iteration_count,
                }
            )

    def _prepare_partial_warmstart(self) -> None:
        """Keep only selected binary schedules as a partial MIP start."""
        model = self.model.model
        warmstart_variable_names = {
            "is_on_chp1",
            "is_on_chp2",
            "is_on_cb",
            "is_charging_VSI",
            "is_discharging_VSI",
        }
        # Remove stale solution values from every variable that should not
        # be part of the MIP start.
        for variable in model.component_objects(Var, active=True):
            if variable.name not in warmstart_variable_names:
                for variable_data in variable.values():
                    variable_data.set_value(
                        None,
                        skip_validation=True,
                    )
        # Shift the previous binary schedules by one index.
        time_steps = list(model.t)
        for variable_name in warmstart_variable_names:
            variable = getattr(model, variable_name)
            old_values = [variable[t].value for t in time_steps]
            for index, t in enumerate(time_steps[:-1]):
                variable[t].set_value(
                    old_values[index + 1],
                    skip_validation=True,
                )
            # Continue the last available state at the horizon end.
            variable[time_steps[-1]].set_value(
                old_values[-1],
                skip_validation=True,
            )
        # Correct the first values using the current observations.
        t_first = model.t.first()
        model.is_on_chp1[t_first].set_value(int(model.HNHT_CHP1System_CHP_bStatusOn.value >= 0.5))
        model.is_on_chp2[t_first].set_value(int(model.HNHT_CHP2System_CHP_bStatusOn.value >= 0.5))
        model.is_on_cb[t_first].set_value(int(model.HNHT_CondensingBoilerSystem_controlState_bStatusOn.value >= 0.5))
        # Make the start consistent with the remaining initial CHP runtimes.
        for t in model.t:
            if model.must_run_initial_chp1[t].value >= 0.5:
                model.is_on_chp1[t].set_value(1)
            if model.must_run_initial_chp2[t].value >= 0.5:
                model.is_on_chp2[t].set_value(1)

    def _sanitize_initial_state(self) -> None:
        model = self.model.model

        # The model permits CHP operation only between 50 and 100 percent load.
        for chp in ("chp1", "chp2"):
            status = getattr(model, f"HNHT_CHP{chp[-1]}System_CHP_bStatusOn")
            operating_point = getattr(
                model,
                f"HNHT_CHP{chp[-1]}System_setPointState_fOperatingPoint",
            )

            if status.value >= 0.5 and operating_point.value < 50:
                log.warning(
                    "%s is on at %.1f %% load, below the minimum; treating it as off for the initial MPC state.",
                    chp.upper(),
                    operating_point.value,
                )
                status.set_value(1)
                operating_point.set_value(60)

        # The model permits boiler operation at no less than 10 percent of 23.7 kW.
        cb_status = model.HNHT_CondensingBoilerSystem_controlState_bStatusOn
        cb_heat_flow = model.HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate
        cb_minimum = 0.1 * 23.7

        if cb_status.value >= 0.5 and cb_heat_flow.value < cb_minimum:
            log.warning(
                "CB is on at %.2f kW, below the %.2f kW minimum; treating it as off for the initial MPC state.",
                cb_heat_flow.value,
                cb_minimum,
            )
            cb_status.set_value(1)
            cb_heat_flow.set_value(3)
