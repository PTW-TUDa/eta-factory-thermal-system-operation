from __future__ import annotations

import ast
import logging
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
from common.action_spaces import AutomaticActionSpace, DRLAgentActionSpace, RuleBasedActionSpace
from common.render import render_hnht_only_episode, render_hnht_only_evaluation_metrics
from eta_utility import timeseries
from eta_utility.eta_x import ConfigOptRun
from eta_utility.eta_x.envs import BaseEnvLive, StateConfig
from eta_utility.type_hints import StepResult, TimeStep
from scipy.special import expit

import eta_factory_thermal_system_operation.eta_hnht_only.common.metrics as metrcis
from eta_factory_thermal_system_operation.eta_hnht_only.common.evaluate_performance import evaluate_episode
from eta_factory_thermal_system_operation.eta_hnht_only.common.state_var_processing import get_state_vars

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600
KG_PER_S_TO_CUBIC_METERS_PER_HOUR = 3.6
ACTION_SPACE_CLASSES = {
    "AutomaticActionSpace": AutomaticActionSpace,
    "RuleBasedActionSpace": RuleBasedActionSpace,
    "DRLAgentActionSpace": DRLAgentActionSpace,
}


class HeatingNetworkHighTemperatureLive(BaseEnvLive):
    """
    ETA-Factory Heating Network High Temperature (HNHT) environment class for live application from BaseEnvLive.

    """

    # set info
    version = "v0"
    description = "(c) Tobias Lademann"

    def __init__(  # noqa: PLR0913
        self,
        env_id: int,
        config_run: ConfigOptRun,
        seed: int | None = None,
        verbose: int = 2,
        callback: Callable | None = None,
        *,
        sampling_time: float,
        episode_duration: TimeStep | str,
        action_space_class: str,
        statevar_scenario: str,
        scenario_time_begin: datetime | str,
        scenario_time_end: datetime | str,
        scenario_files: Sequence[Mapping[str, Any]],
        rel_path_live_connect_config: Path | str,
        live_connect_config_names: list[str],
        bheatingmodeactivated: bool = True,
        **extra_args: Any,
    ):
        # Build your attrs-based config internally
        super().__init__(
            env_id=env_id,
            config_run=config_run,
            sampling_time=sampling_time,
            episode_duration=episode_duration,
            scenario_time_begin=scenario_time_begin,
            scenario_time_end=scenario_time_end,
            rel_path_live_connect_config=rel_path_live_connect_config,
            live_connect_config_names=live_connect_config_names,
            seed=seed,
            verbose=verbose,
            callback=callback,
            extra_args=extra_args,
        )

        # Call the BaseEnvLive initializer with the original signature
        super().__init__(
            env_id=env_id,
            config_run=config_run,
            callback=callback,
            sampling_time=sampling_time,
            episode_duration=episode_duration,
            scenario_time_begin=scenario_time_begin,
            scenario_time_end=scenario_time_end,
            **extra_args,
        )

        self.episode_df = pd.DataFrame()
        self.scenario_time = [self.scenario_time_begin]

        # use as user input, because this datapoint is not available on building automation
        self.bheatingmodeactivated = bheatingmodeactivated

        self.result_path = Path(self.path_results) / f"{self.config_run.name}.csv"
        self.config_path = Path(self.path_results) / f"{self.config_run.name}_info.json"

        self.startTime = datetime.now(timezone.utc)
        self.episode_df = pd.DataFrame()  # init episode statistics

        self.render_episode = render_hnht_only_episode  # define render function to use

        state_var_tuple = get_state_vars(paths_to_csv=statevar_scenario)  # import StateVar from csv
        self.state_config = StateConfig(*state_var_tuple)  # build final state_config

        # import all scenario files
        # add another ffillna cause only values which are missing beceause of resampling are interpolated in eta_utility
        self.scenario_data = self.import_scenario(*scenario_files).ffill()

        try:
            action_space_class_callable = ACTION_SPACE_CLASSES[action_space_class]
        except KeyError as e:
            raise ValueError(f"Invalid action_space_class: '{action_space_class}'") from e

        self.action_space_instance = action_space_class_callable()
        self.action_space = self.action_space_instance.action_space
        self.observation_space = self.state_config.continuous_obs_space()  # get observation_space (always continuous)

        live_connect_config_path_list = []  # create paths to json files
        for element in self._cfg.live_connect_config_names:
            live_connect_config_path_list.append(self.path_env / self._cfg.rel_path_live_connect_config / element)

        self.live_connect_config_path_sequence: Sequence[Path] = live_connect_config_path_list

        # init live connector object
        self._init_live_connector(files=self.live_connect_config_path_sequence)
        self.progress_last_step = 0

    def step(self, action: np.ndarray) -> StepResult:
        """Perform one time step and return its results.

        :param action: Actions to perform in the environment.
        :return: The return value represents the state of the environment after the step was performed.
        """

        # proceed in time
        current_time = datetime.now(timezone.utc)
        self.scenario_time.append(current_time)

        self._actions_valid(action)
        mapped_action = self.action_space_instance.map_action(action)

        observations = super().step(mapped_action)

        self.state["terminate_step"] = not StateConfig.within_abort_conditions(self.state_config, self.state)

        # create dataframe from state_log
        self.episode_df = pd.DataFrame(self.state_log)
        self.episode_df.bfill()
        self.episode_df["scenario_time"] = self.scenario_time

        # convert temperature limits from string to floats
        self.convert_temp_limits_from_str_to_float()

        reward = self.calc_reward()

        # check if episode is over or not
        done = self._done() if not self.state["terminate_step"] else True

        # save episode df as csv file
        if not Path(self.result_path).is_file():
            self.episode_df.to_csv(self.result_path, mode="w", index=False, header=True, sep=";", decimal=",")
        else:
            try:
                self.episode_df.iloc[[-1]].to_csv(
                    self.result_path, mode="a", index=False, header=False, sep=";", decimal=","
                )
            except PermissionError:
                logger.info("Cannot write to .csv file: File is probably used by another program.")

        return observations, reward, done, False, {}

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None) -> np.ndarray:
        """Resets the state of the environment and returns an initial observation.

        Returns: observation (object): the initial observation of the
            space.
        """

        # render episode if reset is called at the end of an episode
        if self.n_steps > 0:
            self.render()

        assert self.state_config is not None, "Set state_config before calling reset function."
        self._reset_state()
        self._init_live_connector()

        return super().reset(seed=seed)

    def calc_additional_state_variables(self):
        """
        This function calculates additional state variables, which are not available as sensor data in the real system.

        """

        # Consumption is positive, production is negative
        self.state["hnht_electricity_consumption"] = (
            self.state["HNHT.CHP1System.P_el"] * 1000  # output is in kW
            + self.state["HNHT.CHP1System.PU32x.P_el"]
            + self.state["HNHT.CHP2System.P_el"] * 1000  # output is in kW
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

        self.state["eta_without_hnht_electric_power"] = (
            self.state["eta_total_electric_power"] - self.state["hnht_electricity_consumption"]
        )

        self.state["s_price_electricity_00h"] = 0.1  # dummy variable
        self.state["bHeatingModeActivated"] = self.bheatingmodeactivated

        # calculate mass flow in kg/s
        self.state["HNHT.HeatExchanger1System.WMZxxx.sensorState.fHeatFlowRate"] = min(
            (
                self.state["HNHT_HNLT.HeatExchanger1System.WMZ215.sensorState.fHeatFlowRate"]
                * 1000
                / (
                    4183
                    * (
                        self.state["HNHT.localState.fUpperTemperature"]
                        - self.state["HNHT_HNLT.HeatExchanger1System.PU315.localState.fTemperatureExternal"]
                    )
                )
            )
            * KG_PER_S_TO_CUBIC_METERS_PER_HOUR,
            self.state["HNHT_HNLT.HeatExchanger1System.PU315.localState.fVolumeFlowRate"],
        )

        self.state["HNHT.BufferStorage.WMZx01.sensorState.fVolumeFlowRate"] = (
            self.state["HNHT.CHP2System.WMZ32x.sensorState.fVolumeFlowRate"]
            + self.state["HNHT.CHP2System.WMZ32x.sensorState.fVolumeFlowRate"]
            + self.state["HNHT.CondensingBoilerSystem.WMZ331.sensorState.fVolumeFlowRate"]
            + self.state["HNHT.VSIStorageSystem.PU306.localState.fVolumeFlowRate"]  # producer pump
            - self.state["HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fVolumeFlowRate"]
            - self.state["HNHT.StaticHeatingSystem.WMZ350.sensorState.fHeatFlowRate"]
            - self.state["HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fVolumeFlowRate"]
            - self.state["HNHT.HeatExchanger1System.WMZxxx.sensorState.fHeatFlowRate"]
            - self.state["HNHT.VSIStorageSystem.PU305.localState.fVolumeFlowRate"]  # consumer pump
        )

    def convert_temp_limits_from_str_to_float(self):
        hnht_temperature_limits = ast.literal_eval(self.state["Strategy.localState.aTemperatureLimits_HNHT"])
        # write into episode dataframe
        (
            self.episode_df["Strategy.localState.aTemperatureLimits_HNHT_upper"],
            self.episode_df["Strategy.localState.aTemperatureLimits_HNHT_lower"],
        ) = hnht_temperature_limits

        # drop string columns
        self.episode_df.drop(columns=["Strategy.localState.aTemperatureLimits_HNHT"])

    def calc_reward(self):
        """
        Not implemented yet.

        :return: 0
        """

        return 0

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
            scale_factors.append(path.get("scale_factors", None))
            rename_cols.update(path.get("rename_cols", {}))
            infer_datetime_from.append(path.get("infer_datetime_cols", "string"))
            time_conversion_str.append(path.get("time_conversion_str", "%Y-%m-%d %H:%M"))

        return timeseries.scenario_from_csv(
            paths=paths,
            resample_time=self.sampling_time,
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

        episode_evaluation_dict = evaluate_episode(self, name_suffix)  # evaluate episode

        # render episode and evaluation metrics
        self.render_episode(self, name_suffix)
        render_hnht_only_evaluation_metrics(self, episode_evaluation_dict, name_suffix)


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
