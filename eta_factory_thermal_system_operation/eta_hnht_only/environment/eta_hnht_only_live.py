from __future__ import annotations

import ast
import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from eta_utility import timeseries
from eta_utility.eta_x import ConfigOptRun
from eta_utility.eta_x.envs import BaseEnvLive, StateConfig
from eta_utility.type_hints import StepResult, TimeStep
from hnht_utils.action_spaces import AutomaticActionSpace, DRLAgentActionSpace, RuleBasedActionSpace
from hnht_utils.evaluation import EpisodeEvaluator
from hnht_utils.render import MetricRender, Plotter
from scipy.special import expit

import eta_factory_thermal_system_operation.common.metrics as metrcis
from eta_factory_thermal_system_operation.common.data_processing import apply_threshold_to_column, replace_nan
from eta_factory_thermal_system_operation.common.state_var_processing import get_state_vars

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
    description = "Heating Network High Temperature Live Environment"
    config_name = "eta_hnht_only_live"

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
        vol_flow_corr_factor: float = 1.0,
        reward_settings,
        **extra_args: Any,
    ):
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

        self.scenario_time_begin = scenario_time_begin

        # use as user input, because this datapoint is not available on building automation
        self.bheatingmodeactivated = bheatingmodeactivated
        self.vol_flow_corr_factor = vol_flow_corr_factor
        self.reward_settings = reward_settings

        self.config_path = Path(self.path_results) / f"{self.config_run.name}_info.json"

        state_var_tuple = get_state_vars(paths_to_csv=statevar_scenario)  # import StateVar from csv
        self.state_config = StateConfig(*state_var_tuple)  # build final state_config

        # import all scenario files
        if scenario_files:
            self.scenario_data = self.import_scenario(*scenario_files).ffill()

        try:
            action_space_class_callable = ACTION_SPACE_CLASSES[action_space_class]
        except KeyError as e:
            raise ValueError(f"Invalid action_space_class: '{action_space_class}'") from e

        self.action_space_instance = action_space_class_callable()
        self.action_space = self.action_space_instance.action_space
        self.observation_space = self.state_config.continuous_obs_space()  # get observation_space (always continuous)

        live_connect_config_path_list = []  # create paths to json files
        for element in live_connect_config_names:
            live_connect_config_path_list.append(self.path_env / rel_path_live_connect_config / element)

        self.live_connect_config_path_sequence: Sequence[Path] = live_connect_config_path_list

        # init live connector object
        self._init_live_connector(files=self.live_connect_config_path_sequence)
        self.progress_last_step = 0

    def step(self, action: np.ndarray) -> StepResult:
        """Perform one time step and return its results.

        :param action: Actions to perform in the environment.
        :return: The return value represents the state of the environment after the step was performed.
        """
        # generate state backup for rl reward calculation
        self.state_backup = self.state.copy()

        self._actions_valid(action)
        mapped_action = self.action_space_instance.map_action(action)

        # implement own step, as the self.step() from BaseEnvLive will fail for action space check due to mapping
        self.n_steps += 1
        self._create_new_state(self.additional_state)

        # Preparation for the setting of the actions, store actions
        node_in = {}
        # Set actions in the opc ua server and read out the observations
        for idx, name in enumerate(self.state_config.actions):
            self.state[name] = mapped_action[idx]
            node_in.update({str(self.state_config.map_ext_ids[name]): mapped_action[idx]})

        # Update scenario data, do one time step in the live connector and store the results.
        self.state.update(self.get_scenario_state())

        results = self.live_connector.step(node_in)

        self.state = {name: results[str(self.state_config.map_ext_ids[name])] for name in self.state_config.ext_outputs}
        self.state.update(self.get_scenario_state())
        self.state_log.append(self.state)

        # Render the environment at each step
        if self.render_mode is not None:
            self.render()

        self.state["terminate_step"] = not StateConfig.within_abort_conditions(self.state_config, self.state)

        # convert temperature limits from string to floats
        self.convert_temp_limits_from_str_to_float()
        self.calc_additional_state_variables()
        reward = self.calc_reward()

        return self._observations(), reward, self._done(), False, {}

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None) -> np.ndarray:
        """Resets the state of the environment and returns an initial observation.

        Returns: observation (object): the initial observation of the
            space.
        """

        if self.n_steps == 0:
            self.additional_state = {}
            self.additional_state.update(
                {"eta_without_hnht_electric_power": 0, "s_price_electricity_00h": 0.1}
            )  # dummy variable

        if self.n_steps > 0:
            self.episode_df = pd.DataFrame(self.state_log)

            # Since in the first reset, not all values are available in the state_log we drop the first row
            self.episode_df = self.episode_df.iloc[1:].reset_index(drop=True)

        if self.n_steps > 0:
            self.render()

        return super().reset(seed=seed)

    def calc_additional_state_variables(self):
        """
        This function calculates additional state variables, which are not available as sensor data in the real system.

        """

        self.state["time"] = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d %H:%M:%S")

        self.state["HNHT.CHP1System.P_el"] = -self.state["HNHT.CHP1System.P_el"]  # convert to negative values
        self.state["HNHT.CHP2System.P_el"] = -self.state["HNHT.CHP2System.P_el"]  # convert to negative values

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

        # calculate volume flow in m^3/h
        self.state["HNHT.HeatExchanger1System.WMZxxx.sensorState.fVolumeFlowRate"] = (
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
            * KG_PER_S_TO_CUBIC_METERS_PER_HOUR
            * self.vol_flow_corr_factor
        )

        self.state["HNHT.BufferStorage.WMZx01.sensorState.fVolumeFlowRate"] = (
            self.state["HNHT.CHP2System.WMZ32x.sensorState.fVolumeFlowRate"]
            + self.state["HNHT.CHP2System.WMZ32x.sensorState.fVolumeFlowRate"]
            + self.state["HNHT.CondensingBoilerSystem.WMZ331.sensorState.fVolumeFlowRate"]
            + self.state["HNHT.VSIStorageSystem.PU306.localState.fVolumeFlowRate"]  # producer pump
            - self.state["HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fVolumeFlowRate"]
            - self.state["HNHT.StaticHeatingSystem.WMZ350.sensorState.fVolumeFlowRate"]
            - self.state["HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fVolumeFlowRate"]
            - self.state["HNHT.HeatExchanger1System.WMZxxx.sensorState.fVolumeFlowRate"]
            - self.state["HNHT.VSIStorageSystem.PU305.localState.fVolumeFlowRate"]  # consumer pump
        )

        # set algorithm permission here, because datapoint is not available in real system
        self.state["Strategy.hnhtControl.bAlgorithmPermission"] = 1
        if (
            self.state["HNHT.localState.fMidTemperature"]
            > self.state["Strategy.localState.aTemperatureLimits_HNHT_upper"]
        ) or (
            self.state["HNHT.localState.fMidTemperature"]
            < self.state["Strategy.localState.aTemperatureLimits_HNHT_lower"]
        ):
            self.state["Strategy.hnhtControl.bAlgorithmPermission"] = 0

    def convert_temp_limits_from_str_to_float(self):
        if isinstance(self.state["Strategy.localState.aTemperatureLimits_HNHT"], str):
            hnht_temperature_limits = ast.literal_eval(self.state["Strategy.localState.aTemperatureLimits_HNHT"])
            (
                self.state["Strategy.localState.aTemperatureLimits_HNHT_lower"],
                self.state["Strategy.localState.aTemperatureLimits_HNHT_upper"],
            ) = hnht_temperature_limits
        else:
            logger.warning("Temperature limits can not be converted from string to float. Using backup state.")
            self.state["Strategy.localState.aTemperatureLimits_HNHT_lower"] = self.state_backup[
                "Strategy.localState.aTemperatureLimits_HNHT_lower"
            ]
            self.state["Strategy.localState.aTemperatureLimits_HNHT_upper"] = self.state_backup[
                "Strategy.localState.aTemperatureLimits_HNHT_upper"
            ]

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

    def render(self, name_suffix=""):
        file_name_prefix = f"{self.config_run.name}_{self.n_episodes:03d}-{self.env_id:02d}"

        file_name_episode_df = Path(f"{file_name_prefix}_episode{name_suffix}.csv")
        file_name_episode_df_raw = Path(f"{file_name_prefix}_episode{name_suffix}_raw.csv")
        file_name_episode_df_real2sim = Path(f"{file_name_prefix}_episode{name_suffix}_real2sim.csv")

        self.episode_df.to_csv(
            path_or_buf=Path(self.path_results) / file_name_episode_df_raw,
            sep=";",
            decimal=",",
        )

        # filter heat counter values
        heat_flow_names_to_filer = [
            "HNHT.CHP1System.WMZ32x.sensorState.fHeatFlowRate",
            "HNHT.CHP2System.WMZ32x.sensorState.fHeatFlowRate",
            "HNHT.CondensingBoilerSystem.WMZ331.sensorState.fHeatFlowRate",
            "HNHT.VSIStorageSystem.localState.fHeatFlowRate",
            "HNHT.VSIStorageSystem.WMZ305.sensorState.fHeatFlowRate",
            "HNHT.StaticHeatingSystem.WMZ350.sensorState.fHeatFlowRate",
            "HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fHeatFlowRate",
            "HNHT_HNLT.HeatExchanger1System.WMZ215.sensorState.fHeatFlowRate",
        ]

        self.episode_df = apply_threshold_to_column(
            self.episode_df, heat_flow_names_to_filer, lower_threshold=-10000, upper_threshold=10000
        )
        self.episode_df = replace_nan(self.episode_df, heat_flow_names_to_filer)

        # apply threshold since sensor cannot measure negative volume flows and gives faulty values during startup
        volume_flow_names_to_filter = [
            "HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fVolumeFlowRate",
            "HNHT.StaticHeatingSystem.WMZ350.sensorState.fVolumeFlowRate",
        ]
        self.episode_df = apply_threshold_to_column(
            self.episode_df, volume_flow_names_to_filter, lower_threshold=0, upper_threshold=10
        )
        self.episode_df = replace_nan(self.episode_df, volume_flow_names_to_filter)

        self.episode_df.to_csv(
            path_or_buf=Path(self.path_results) / file_name_episode_df,
            sep=";",
            decimal=",",
        )

        # save extra episode df for real2sim simulation
        episode_df_real2sim = pd.DataFrame()
        episode_df_real2sim = pd.DataFrame(
            {
                "static_heating_thermal_load": -self.episode_df[
                    "HNHT.StaticHeatingSystem.WMZ350.sensorState.fHeatFlowRate"
                ],
                "central_machine_heating_thermal_load": -self.episode_df[
                    "HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fHeatFlowRate"
                ],
                "hex1_thermal_load": -self.episode_df[
                    "HNHT_HNLT.HeatExchanger1System.WMZ215.sensorState.fHeatFlowRate"
                ],
                "central_machine_heating_volume_flow": self.episode_df[
                    "HNHT.CentralMachineHeatingSystem.WMZ300.sensorState.fVolumeFlowRate"
                ],
                "static_heating_volume_flow": self.episode_df[
                    "HNHT.StaticHeatingSystem.WMZ350.sensorState.fVolumeFlowRate"
                ],
                "hex1_volume_flow_hnht": self.episode_df[
                    "HNHT.HeatExchanger1System.WMZxxx.sensorState.fVolumeFlowRate"
                ],
                "bproductionmodeactivated": self.episode_df["bProductionModeActivated"].astype(float),
                "bheatingmodeactivated": self.episode_df["bHeatingModeActivated"].astype(float),
                "t_amb": self.episode_df["T_ambient"],
                "electricity_price_sin": self.episode_df["s_price_electricity_00h"],
                "eta_without_hnht_electric_power": self.episode_df["eta_without_hnht_electric_power"],
                "buffer_storage_upper_temperature": self.episode_df["HNHT.localState.fUpperTemperature"],
                "buffer_storage_mid_temperature": self.episode_df["HNHT.localState.fMidTemperature"],
                "buffer_storage_lower_temperature": self.episode_df["HNHT.localState.fLowerTemperature"],
                "vsi_storage_upper_temperature": self.episode_df[
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature"
                ],
                "vsi_storage_mid_temperature": self.episode_df[
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature"
                ],
                "vsi_storage_lower_temperature": self.episode_df[
                    "HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature"
                ],
                "time": self.episode_df["time"],
            }
        )

        episode_df_real2sim = episode_df_real2sim.set_index("time")  # optional, only if not already set

        episode_df_real2sim.to_csv(
            path_or_buf=Path(self.path_results) / file_name_episode_df_real2sim,
            sep=";",
            decimal=",",
            index=True,
        )

        # define file names
        metric_file_name = Path(f"{file_name_prefix}_episode_evaluation{name_suffix}.json")
        metric_render_file_name = Path(f"{file_name_prefix}_episode{name_suffix}_evaluation.pdf")
        plot_file_name = Path(f"{file_name_prefix}_episode{name_suffix}.png")

        epsidoe_evaluater = EpisodeEvaluator(
            path_results=self.path_results,
            episode_df=self.episode_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
        )
        episode_evaluation_dict = epsidoe_evaluater.evaluate_hnht_only_episode(save_name=metric_file_name)

        metric_render = MetricRender(path_results=self.path_results)
        metric_render.render_hnht_only_evaluation_metrics(
            save_name=metric_render_file_name, episode_evaluation_dict=episode_evaluation_dict
        )

        plotter = Plotter(
            path_results=self.path_results,
            episode_df=self.episode_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
            episode_datetime_begin=self.scenario_time_begin,
        )
        plotter.render_hnht_only_live_episode(save_name=plot_file_name)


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
