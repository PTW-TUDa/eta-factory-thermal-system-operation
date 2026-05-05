from __future__ import annotations

from datetime import timedelta
from logging import getLogger
from typing import TYPE_CHECKING

import numpy as np
from eta_ctrl.agents import MpcAgent

if TYPE_CHECKING:
    from typing import Any

log = getLogger(__name__)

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
        scenario_df = scenario_manager.scenarios.copy()
        scenario_df["target_temp"] = np.where(
            scenario_df["bproductionmodeactivated"] == 1,
            68.0,
            54.0,
        )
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

        return updated_action, state
