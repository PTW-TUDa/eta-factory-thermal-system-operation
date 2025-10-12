from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from eta_utility import timeseries
from eta_utility.eta_x import ConfigOptRun
from eta_utility.eta_x.envs import BaseEnvSim, StateConfig
from eta_utility.type_hints import StepResult, TimeStep
from gymnasium.utils import seeding
from hnht_utils.action_spaces import AutomaticActionSpace, DRLAgentActionSpace, RuleBasedActionSpace
from hnht_utils.evaluation import EpisodeEvaluator
from hnht_utils.render import MetricRender, Plotter
from scipy.special import expit

import eta_factory_thermal_system_operation.common.metrics as metrcis
from eta_factory_thermal_system_operation.common.state_var_processing import get_state_vars

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600
ACTION_SPACE_CLASSES = {
    "AutomaticActionSpace": AutomaticActionSpace,
    "RuleBasedActionSpace": RuleBasedActionSpace,
    "DRLAgentActionSpace": DRLAgentActionSpace,
}


class HeatingNetworkHighTemperature(BaseEnvSim):
    """
    ETA-Factory Heating Network High Temperature (HNHT) environment class from BaseEnvSim.

    """

    # set info
    version = "v0"
    description = "Heating Network High Temperature Live Environment"
    fmu_name = "eta_hnht_only"

    def __init__(  # noqa: PLR0913
        self,
        env_id: int,
        config_run: ConfigOptRun,  # config_run contains run_name, general_settings, path_settings, env_info
        verbose: int = 2,
        callback: Callable | None = None,
        *,
        sampling_time: float,
        episode_duration: TimeStep | str,
        log_remaining_time: bool = False,
        action_space_class: str,
        statevar_scenario: str,
        fmu_parameters_path: str,
        scenario_time_begin: datetime.datetime | str,
        scenario_time_end: datetime.datetime | str,
        scenario_files: Sequence[Mapping[str, Any]],
        random_sampling,
        real_scenario_path: Path | None = None,
        buffer_storage_upper_init_range,
        buffer_storage_mid_init_range,
        buffer_storage_lower_init_range,
        vsi_storage_upper_init_range,
        vsi_storage_mid_init_range,
        vsi_storage_lower_init_range,
        consider_algorithm_permission,
        reward_settings,
        **kwargs: Any,
    ):
        super().__init__(
            env_id=env_id,
            config_run=config_run,
            verbose=verbose,
            callback=callback,
            sampling_time=sampling_time,
            episode_duration=episode_duration,
            scenario_time_begin=scenario_time_begin,
            scenario_time_end=scenario_time_end,
            **kwargs,
        )

        # make variables readable class-wide
        self.log_remaining_time = log_remaining_time
        self.action_space_class = action_space_class
        self.statevar_scenario = statevar_scenario
        self.random_sampling = random_sampling

        self.real_scenario_path = real_scenario_path

        self.buffer_storage_upper_init_range = buffer_storage_upper_init_range
        self.buffer_storage_mid_init_range = buffer_storage_mid_init_range
        self.buffer_storage_lower_init_range = buffer_storage_lower_init_range
        self.vsi_storage_upper_init_range = vsi_storage_upper_init_range
        self.vsi_storage_mid_init_range = vsi_storage_mid_init_range
        self.vsi_storage_lower_init_range = vsi_storage_lower_init_range

        self.consider_algorithm_permission = consider_algorithm_permission
        self.reward_settings = reward_settings

        with Path.open(fmu_parameters_path, "r") as f:  # read json file for fmu params
            self.fmu_parameters = json.load(f)["fmu_parameters"]  # only access fmu_parameters

        # get current time
        self.startTime = datetime.now(timezone.utc)

        # init episode statistics
        self.episode_df = pd.DataFrame()

        # initialize integrators and longtime stats
        self.initial_resets = 0

        # import StateVar from csv
        state_var_tuple = get_state_vars(paths_to_csv=statevar_scenario)

        # build final state_config
        self.state_config = StateConfig(*state_var_tuple)

        # import all scenario files
        # add another ffillna cause only values which are missing beceause of resampling are interpolated in eta_utility
        self.scenario_data = self.import_scenario(*scenario_files).ffill()

        try:
            action_space_class_callable = ACTION_SPACE_CLASSES[action_space_class]
        except KeyError as e:
            raise ValueError(f"Invalid action_space_class: '{action_space_class}'") from e

        self.action_space_instance = action_space_class_callable()
        self.action_space = self.action_space_instance.action_space

        # get observation_space (always continuous)
        self.observation_space = self.state_config.continuous_obs_space()

    def step(self, action: np.ndarray) -> StepResult:
        """
        Perform one time step and return its results.

        :param action: Actions to perform in the environment.
        :return: The return value represents the state of the environment after the step was performed.
        """
        # generate state backup for rl reward calculation
        self.state_backup = self.state.copy()

        # check actions for vilidity, perform simulation step and load new external values for the next time step
        self._actions_valid(action)
        mapped_action = self.action_space_instance.map_action(action)
        self.state["step_success"], _ = self._update_state(mapped_action)

        # check if sim step was successful
        if self.state["step_success"]:
            # check if state is in valid boundaries
            self.state["terminate_step"] = not StateConfig.within_abort_conditions(self.state_config, self.state)

            # check for algorithm permission and terminate episode, if necessary
            if self.consider_algorithm_permission:
                self.state["terminate_step"] = not self.state["Strategy.hnhtControl.bAlgorithmPermission"]
        else:
            self.state = self.state_backup  # set state to state backup to allow reward and additional state calculation
            self.state["terminate_step"] = True
            logger.info("Simulation step was not successful. Reset current state...")

        # check if episode is over or not
        done = self._done() if not self.state["terminate_step"] else True

        estimated_remaining_time = (
            (datetime.now(timezone.utc) - self.startTime)
            / self.n_steps
            * (self.episode_duration / self.sampling_time - self.n_steps)
        )
        total_steps = self.episode_duration / self.sampling_time

        if self.log_remaining_time:
            logger.info(
                "Episode: %s | Progress: %s of %s time steps - Estimated remaining time: %s",
                self.n_episodes,
                self.n_steps,
                total_steps,
                estimated_remaining_time,
            )

        # calculate additional state information
        self.calc_additional_state_variables()

        # calculate reward
        reward = self.calc_reward()

        # update state_log
        self.state_log.append(self.state)

        observations = self._observations()

        return observations, reward, done, False, {}

    def calc_additional_state_variables(self):
        """
        This function calculates additional state variables, which are not available in the simulation model.

        """

        # Consumption is positive, production is negative

        self.state["hnht_electricity_consumption"] = (
            self.state["HNHT.CHP1System.P_el"] * 1000  # output of sim is in kW
            + self.state["HNHT.CHP1System.PU32x.P_el"]
            + self.state["HNHT.CHP2System.P_el"] * 1000  # output of sim is in kW
            + self.state["HNHT.CHP2System.PU32x.P_el"]
            + self.state["HNHT.VSIStorageSystem.PU305.P_el"]
            + self.state["HNHT.VSIStorageSystem.PU306.P_el"]
        ) / 1000  # unit kW

        self.state["hnht_gas_consumption"] = (
            self.state["HNHT.CHP1System.P_gas"]
            + self.state["HNHT.CHP2System.P_gas"]
            + self.state["HNHT.CondensingBoilerSystem.P_gas"]
        )  # unit kW

        # the target temperature in the HNHT is 55°C for building mode and 70 for production mode
        target_temperature = 70 if self.state["bProductionModeActivated"] else 55
        self.state["absolute_temperature_error"] = metrcis.abs_temperature_error_heating_network(
            temperature=self.state["HNHT.localState.fUpperTemperature"], target_temperature=target_temperature
        )

    def calc_reward(self):
        """
        Calculates the step reward for reinforcement learning agents. Needs to be called from step()
        method after state update.

        All costs are calculated in € (positive values), the return is multiplied by -1 since the agent
        optimized for max. reward.

        :return: Normalized or non-normalized reward
        :rtype: Real
        """

        gas_price = 0.08  # [€/kWh]

        # switching costs helper function
        def switch_cost(u_old, u_new, penalty):
            if (u_old <= 0 and u_new > 0) or (u_old > 0 and u_new <= 0):  # if u_old != u_new :
                return penalty  # else 0.1*penalty*abs(u_new - u_old)
            return 0

        # energy costs
        if self.state["eta_without_hnht_electric_power"] + self.state["hnht_electricity_consumption"] > 0:
            self.state["electric_costs"] = (
                self.state["s_price_electricity_00h"]
                * self.state["hnht_electricity_consumption"]
                * self.sampling_time
                / SECONDS_PER_HOUR
            )
        else:
            self.state["electric_costs"] = (
                self.state["s_price_electricity_00h"]
                * self.state["eta_without_hnht_electric_power"]
                * self.sampling_time
                / SECONDS_PER_HOUR
            )

        self.state["gas_costs"] = gas_price * self.state["hnht_gas_consumption"] * self.sampling_time / SECONDS_PER_HOUR

        self.state["maintenance_costs"] = (
            self.reward_settings["chp1_maintenance_costs"]
            * self.state["HNHT.CHP1System.CHP.bStatusOn"]
            * self.sampling_time
            / SECONDS_PER_HOUR
        ) + (
            self.reward_settings["chp2_maintenance_costs"]
            * self.state["HNHT.CHP2System.CHP.bStatusOn"]
            * self.sampling_time
            / SECONDS_PER_HOUR
        )  # maintenance costs are in euro per hour

        # temperature costs
        self.state["temperature_costs"] = -(
            self.reward_settings["temperature_costs"] * self.state["absolute_temperature_error"]
        )
        # costs are positive, since absolute temperature error is negative

        # switch costs
        self.state["switching_costs"] = (
            switch_cost(
                self.state_backup["HNHT.CHP1System.CHP.bStatusOn"],
                self.state["HNHT.CHP1System.CHP.bStatusOn"],
                self.reward_settings["chp1_switching_costs"],
            )
            + switch_cost(
                self.state_backup["HNHT.CHP2System.CHP.bStatusOn"],
                self.state["HNHT.CHP2System.CHP.bStatusOn"],
                self.reward_settings["chp2_switching_costs"],
            )
            + switch_cost(
                self.state_backup["HNHT.CondensingBoilerSystem.controlState.bStatusOn"],
                self.state["HNHT.CondensingBoilerSystem.controlState.bStatusOn"],
                self.reward_settings["CondensingBoiler_switching_costs"],
            )
            + switch_cost(
                self.state_backup["HNHT.VSIStorageSystem.controlState.bStatusOn"],
                self.state["HNHT.VSIStorageSystem.controlState.bStatusOn"],
                self.reward_settings["vsi_storage_switching_costs"]
                + switch_cost(
                    self.state_backup["HNHT.VSIStorageSystem.localState.bLoading"],
                    self.state["HNHT.VSIStorageSystem.localState.bLoading"],
                    self.reward_settings["vsi_storage_switching_costs"],
                ),
            )
        )

        # other costs
        self.state["termination_costs"] = (
            self.reward_settings["termination_costs"]
            if not self.state["Strategy.hnhtControl.bAlgorithmPermission"]
            else 0
        )

        # total reward
        self.state["reward_total"] = (
            self.state["electric_costs"]
            + self.state["gas_costs"]
            + self.state["maintenance_costs"]
            + self.state["temperature_costs"]
            + self.state["switching_costs"]
            + self.state["termination_costs"]
        )

        return -self.state["reward_total"]

    def reset(self, *, seed: int | None = None):
        """Resets the state of the environment and returns an initial observation.

        Returns: observation (object): the initial observation of the
            space.
        """

        # Hack to work around the current issue of non deterministic seeding of first episode
        if self.initial_resets == 0 and seed is not None:
            self._np_random, _ = seeding.np_random(seed - 1)

        # save episode's stats
        if self.n_steps > 0:
            # create dataframe from state_log
            self.episode_df = pd.DataFrame(self.state_log)

            # Since for the actions, there are no value for the first time step, so we bfill the generated NaNs
            self.episode_df = self.episode_df.bfill().infer_objects(copy=False)

        self.set_fmu_params()

        # get current slice of timeseries dataframe and one additional step because step 0 = init conditions
        self.ts_current = timeseries.df_time_slice(
            df=self.scenario_data,
            time_begin=self.scenario_time_begin,
            time_end=self.scenario_time_end,
            total_time=self.episode_duration + self.sampling_time,
            random=self.np_random if self.random_sampling else False,
        )

        # read current date time
        self.episode_datetime_begin = self.ts_current.index[0]

        # get current time
        self.startTime = datetime.now(timezone.utc)

        # reset RNG, hack to work around the current issue of non deterministic seeding of first episode
        if self.initial_resets == 0:
            self._np_random = None
        self.initial_resets += 1

        # receive observations from simulation and return them
        return super().reset(seed=seed)

    def set_fmu_params(self):
        """
        This function set the init params for the fmu simulation model.
        The model_parameters consists of:
            - initial temperatures
            - identified model parameters (fmu_parameters)
        """
        self.model_parameters = {}

        self.model_parameters["T_start"] = 45 + 273.15  # starting temperature of all volumes except buffer and VSI
        self.model_parameters["BufferStorage_T_start_upper"] = (
            self.np_random.uniform(self.buffer_storage_upper_init_range[0], self.buffer_storage_upper_init_range[1])
            + 273.15
        )
        self.model_parameters["BufferStorage_T_start_mid"] = (
            self.np_random.uniform(self.buffer_storage_mid_init_range[0], self.buffer_storage_mid_init_range[1])
            + 273.15
        )
        self.model_parameters["BufferStorage_T_start_lower"] = (
            self.np_random.uniform(self.buffer_storage_lower_init_range[0], self.buffer_storage_lower_init_range[1])
            + 273.15
        )
        self.model_parameters["VSIStorageSystem_T_start_upper"] = (
            self.np_random.uniform(self.vsi_storage_upper_init_range[0], self.vsi_storage_upper_init_range[1]) + 273.15
        )
        self.model_parameters["VSIStorageSystem_T_start_mid"] = (
            self.np_random.uniform(self.vsi_storage_mid_init_range[0], self.vsi_storage_mid_init_range[1]) + 273.15
        )
        self.model_parameters["VSIStorageSystem_T_start_lower"] = (
            self.np_random.uniform(self.vsi_storage_lower_init_range[0], self.vsi_storage_lower_init_range[1]) + 273.15
        )

        for name in self.fmu_parameters:
            self.model_parameters[name] = self.fmu_parameters[name]

    def import_scenario(self, *scenario_paths: Mapping[str, Any], prefix_renamed: bool = True) -> pd.DataFrame:
        paths = []
        prefix = []
        int_methods = []
        scale_factors = []
        rename_cols = {}
        infer_datetime_from = []
        time_conversion_str = []

        for path in scenario_paths:
            paths.append(self.path_scenarios / path["path"])
            prefix.append(path.get("prefix", None))
            int_methods.append(path.get("interpolation_method", None))
            resample_time = path.get("resample_time", self.sampling_time)
            scale_factors.append(path.get("scale_factors", None))
            rename_cols.update(path.get("rename_cols", {}))
            infer_datetime_from.append(path.get("infer_datetime_cols", "string"))
            time_conversion_str.append(path.get("time_conversion_str", "%Y-%m-%d %H:%M"))

        # set random to False
        return timeseries.scenario_from_csv(
            paths=paths,
            resample_time=resample_time,
            start_time=self.scenario_time_begin,
            end_time=self.scenario_time_end,
            random=False,
            interpolation_method=int_methods,
            scaling_factors=scale_factors,
            rename_cols=rename_cols,
            prefix_renamed=prefix_renamed,
            infer_datetime_from=infer_datetime_from,
            time_conversion_str=time_conversion_str,
        )

    def render(self, mode="human", name_suffix=""):
        episode_df_file_name = (
            f"{self.config_run.name}_"
            f"{str(self.n_episodes).zfill(3)}-"
            f"{str(self.env_id).zfill(2)}_episode"
            f"{name_suffix}.csv"
        )

        file_path = Path(self.path_results) / episode_df_file_name

        self.episode_df.to_csv(
            path_or_buf=file_path,
            sep=";",
            decimal=",",
        )

        # define file names
        file_name_prefix = f"{self.config_run.name}_{self.n_episodes:03d}-{self.env_id:02d}"

        file_name_ep_metrics = Path(f"{file_name_prefix}_episode_evaluation{name_suffix}.json")
        file_name_sim2real_metrics = Path(f"{file_name_prefix}_episode_evaluation_sim2real{name_suffix}.json")
        render_name_ep_metrics = Path(f"{file_name_prefix}_episode{name_suffix}_evaluation.pdf")
        render_name_sim2real_metrics = Path(f"{file_name_prefix}_episode{name_suffix}_sim2real_evaluation.pdf")
        plot_name_ep = Path(f"{file_name_prefix}_episode{name_suffix}.png")
        plot_name_sim2real = Path(f"{file_name_prefix}_episode{name_suffix}_real2sim.png")
        plot_name_sim2real_min = Path(f"{file_name_prefix}_episode{name_suffix}_real2sim_min.png")

        episode_evaluator = EpisodeEvaluator(
            path_results=self.path_results,
            episode_df=self.episode_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
        )
        episode_evaluation_dict = episode_evaluator.evaluate_hnht_only_episode(save_name=file_name_ep_metrics)

        metric_render = MetricRender(path_results=self.path_results)
        metric_render.render_hnht_only_evaluation_metrics(
            save_name=render_name_ep_metrics, episode_evaluation_dict=episode_evaluation_dict
        )

        plotter = Plotter(
            path_results=self.path_results,
            episode_df=self.episode_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
            episode_datetime_begin=self.episode_datetime_begin,
        )
        plotter.render_hnht_only_sim_episode(save_name=plot_name_ep)

        if self.real_scenario_path is not None:
            plotter.render_hnht_only_real2sim(save_name=plot_name_sim2real, real_scenario_path=self.real_scenario_path)
            plotter.render_minimal_hnht_only_real2sim(
                save_name=plot_name_sim2real_min, real_scenario_path=self.real_scenario_path
            )

            episode_sim2real_gap_dict = episode_evaluator.evaluate_hnht_only_sim2real_gap(
                save_name=file_name_sim2real_metrics, real_scenario_path=self.real_scenario_path
            )

            metric_render.render_hnht_only_evaluation_metrics(
                save_name=render_name_sim2real_metrics, episode_evaluation_dict=episode_sim2real_gap_dict
            )


def reward_boundary(state, state_min, state_max, reward, penalty, smoothed=True, k=1):
    """
    reward function for boundaries enabling hard reward/penalties or smoothed by sigmoid function
    Parameters
    -----
        state : (float)
            the state value to be checked
        min : (float) or None
        max : (float) or None
        reward : (float)
            reward given if within min/max boundary
        penalty : (float)
            penalty given if outside of min/max boundary
        smoothed : (bool)
            should reward be smoothed by use if sigmoid function ?
        k : (float)
            modify width of sigmoid smoothing 1/(1+exp(-k*x)) - higher is steeper
    """
    # catch cases when min/max are not defined
    if state_min is None:
        state_min = -1e10
    if state_max is None:
        state_max = 1e10

    if smoothed:
        return (
            reward
            - (reward + penalty) * (expit(k * (state - state_max)) + expit(k * (state_min - state)))
            - k * max(state - state_max, 0)
            - k * max(state_min - state, 0)
        )
    return reward if (state > state_min and state < state_max) else -penalty
