# ruff: noqa: N999 -- Keep the experiment's configured module name.
from __future__ import annotations

import ast
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from eta_ctrl.config import RunInfo
from eta_ctrl.envs import LiveEnv, StateConfig
from eta_ctrl.util.type_annotations import TimeStep

if TYPE_CHECKING:
    from eta_ctrl.util.type_annotations import StepResult

from eta_factory_thermal_system_operation.common import metrics
from eta_factory_thermal_system_operation.common.live_safety import verify_live_system_confirmation
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.plot_bidding_log import (
    maybe_render_mbc_bidding_plots_after_episode,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    AutomaticActionMap,
    BaseActionMap,
    DRLAgentMultiDiscreteActionMap,
    MPCActionMap,
    RuleBasedActionMap,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.live_episode_render import LiveEpisodeRenderer
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.reward_calculation import RewardCalculator

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600
KG_PER_S_TO_CUBIC_METERS_PER_HOUR = 3.6


class HeatingNetworkHighTemperatureLive(LiveEnv):
    """
    ETA-Factory Heating Network High Temperature (HNHT) environment class for live application from BaseEnvLive.

    """

    # set info
    version = "v0"
    description = "Heating Network High Temperature Live Environment"

    def __init__(  # noqa: PLR0913
        self,
        env_id: int,
        run_info: RunInfo,
        seed: int | None = None,
        verbose: int = 2,
        callback: Callable | None = None,
        *,
        episode_duration: TimeStep | str,
        sampling_time: TimeStep,
        action_space_map: str,
        state_config: StateConfig,
        config_name: str,
        scenario_time_begin: datetime | str,
        vol_flow_corr_factor: float = 1.0,
        consider_algorithm_permission: bool = False,
        reward_settings,
        **kwargs: Any,
    ):
        verify_live_system_confirmation()
        self._config_name = config_name  # live config name
        super().__init__(
            env_id=env_id,
            run_info=run_info,
            sampling_time=sampling_time,
            episode_duration=episode_duration,
            state_config=state_config,
            seed=seed,
            verbose=verbose,
            callback=callback,
            **kwargs,
        )

        self.scenario_time_begin = scenario_time_begin

        # use as user input, because this datapoint is not available on building automation
        self.vol_flow_corr_factor = vol_flow_corr_factor
        self.reward_settings = reward_settings
        self.consider_algorithm_permission = consider_algorithm_permission

        self.config_path = Path(self.series_results_path) / f"{self.run_info.name}_info.json"

        self.state_config = state_config

        available_action_maps: dict[str, type[BaseActionMap]] = {
            "AutomaticActionMap": AutomaticActionMap,
            "RuleBasedActionMap": RuleBasedActionMap,
            "DRLAgentMultiDiscreteActionMap": DRLAgentMultiDiscreteActionMap,
            "MPCActionMap": MPCActionMap,
        }

        if action_space_map in available_action_maps:
            self.action_space_map = available_action_maps[action_space_map](
                state_config_actions=self.state_config.actions
            )
            self.action_space = self.action_space_map.action_space
        else:
            raise ValueError(f"Action space class '{action_space_map}' is not in {available_action_maps}.")

        self.reward_calculator = RewardCalculator(
            sampling_time=self.sampling_time,
            reward_settings=self.reward_settings,
        )

    @property
    def config_name(self) -> str:
        return self._config_name

    def _reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:

        info = super()._reset(seed=seed, options=options)

        self._initialize_derived_state_variables()

        return info

    def _initialize_derived_state_variables(self) -> None:
        """Make derived observations available before the first environment step."""
        self.state["HNHT_CHP1System_CHP_runtime"] = np.array([0.0])
        self.state["HNHT_CHP2System_CHP_runtime"] = np.array([0.0])
        self.state["total_thermal_load"] = np.array([0.0])
        self.state["hnht_electricity_consumption"] = np.array([0.0])
        self.state["hnht_gas_consumption"] = np.array([0.0])

    def _step(self) -> StepResult:
        """Perform one time step and return its results.

        :param action: Actions to perform in the environment.
        :return: The return value represents the state of the environment after the step was performed.
        """
        # generate state backup for rl reward calculation
        if not hasattr(self, "previous_state") or self.n_steps == 0:
            self.previous_state = {}

        # Perform simulation step via parent class
        _, terminated, truncated, info = super()._step()

        # terminate if no algorithm permission and permission should be considered
        if self.consider_algorithm_permission:
            terminated = not self.state["Strategy_localState_bAlgorithmPermission_HNHT"]

        if terminated:
            # Set state to previous state to allow reward calculation
            self.state = self.previous_state.copy()
            logger.info("Simulation step was not successful. Reset current state...")

        self.state["terminate_step"] = terminated  # write terminated to state

        # Calculate additional state information
        self._convert_temp_limits_from_str_to_float()
        self._calc_additional_state_variables()

        # Calculate reward (uses self.previous_state for comparison)
        reward = self.calc_reward()

        # Store current state for reward calculation
        self.previous_state = self.state.copy()

        return reward, terminated, truncated, info

    def step(self, action: np.ndarray) -> StepResult:
        """
        Overwriting the step() from BaseEnv to use custom action space.
        """

        # get mapped action
        mapped_action = self.action_space_map.map_action(action)
        observation, reward, terminated, truncated, info = super().step(action=mapped_action)

        return observation, reward, terminated, truncated, info

    def _actions_valid(self, action: np.ndarray | dict) -> None:
        """Overwrite base env method as it fails for custom action spaces.

        :param action: Actions taken by the agent.
        """
        pass

    def _calc_additional_state_variables(self):
        """
        This function calculates additional state variables, which are not available as sensor data in the real system.

        """

        self.state["time"] = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d %H:%M:%S")

        # Consumption is positive, production is negative; pump unit is already kW
        self.state["hnht_electricity_consumption"] = (
            self.state["HNHT_CHP1System_P_el"]
            + self.state["HNHT_CHP1System_PU32x_P_el"]
            + self.state["HNHT_CHP2System_P_el"]
            + self.state["HNHT_CHP2System_PU32x_P_el"]
            + self.state["HNHT_VSIStorageSystem_PU305_P_el"]
            + self.state["HNHT_VSIStorageSystem_PU306_P_el"]
        )  # unit kW

        self.state["hnht_gas_consumption"] = (
            self.state["HNHT_CHP1System_P_gas"]
            + self.state["HNHT_CHP2System_P_gas"]
            + self.state["HNHT_CondensingBoilerSystem_P_gas"]
        )  # unit kW

        # the target temperature in the HNHT is 55°C for building mode and 70 for production mode
        target_temperature = 70 if self.state["bProductionModeActivated"] else 55
        self.state["absolute_temperature_error"] = metrics.abs_temperature_error_heating_network(
            temperature=self.state["HNHT_localState_fUpperTemperature"], target_temperature=target_temperature
        )

        self.state["total_thermal_load"] = (
            self.state["HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate"]
            + self.state["HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate"]
            + self.state["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"]
        )

        # calculate volume flow in m^3/h
        self.state["HNHT_HeatExchanger1System_WMZxxx_sensorState_fVolumeFlowRate"] = (
            (
                self.state["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"]
                * 1000
                / (
                    4183
                    * (
                        self.state["HNHT_localState_fUpperTemperature"]
                        - self.state["HNHT_HNLT_HeatExchanger1System_PU315_localState_fTemperatureExternal"]
                    )
                )
            )
            * KG_PER_S_TO_CUBIC_METERS_PER_HOUR
            * self.vol_flow_corr_factor
        )

        # calulcate chp runtime
        self._update_runtime(
            "HNHT_CHP1System_CHP_bStatusOn",
            "HNHT_CHP1System_CHP_runtime",
        )

        self._update_runtime(
            "HNHT_CHP2System_CHP_bStatusOn",
            "HNHT_CHP2System_CHP_runtime",
        )

    def _update_runtime(self, status_key: str, runtime_key: str) -> None:
        """Update runtime since last start (in hours)."""

        previous_runtime = self.previous_state.get(runtime_key, np.array([0.0]))

        if self.state[status_key][0]:
            self.state[runtime_key] = previous_runtime + self.sampling_time / SECONDS_PER_HOUR
        else:
            self.state[runtime_key] = np.array([0.0])

    def _convert_temp_limits_from_str_to_float(self):
        if isinstance(self.state["Strategy_localState_aTemperatureLimits_HNHT"].item(), str):
            hnht_temperature_limits = ast.literal_eval(self.state["Strategy_localState_aTemperatureLimits_HNHT"].item())

            self.state["Strategy_localState_aTemperatureLimits_HNHT_lower"] = np.array(
                float(hnht_temperature_limits[0])
            )
            self.state["Strategy_localState_aTemperatureLimits_HNHT_upper"] = np.array(
                float(hnht_temperature_limits[1])
            )
        else:
            # this might be the case in connection issues
            logger.warning("Temperature limits can not be converted from string to float. Using backup state.")
            self.state["Strategy_localState_aTemperatureLimits_HNHT_lower"] = self.previous_state[
                "Strategy_localState_aTemperatureLimits_HNHT_lower"
            ]
            self.state["Strategy_localState_aTemperatureLimits_HNHT_upper"] = self.previous_state[
                "Strategy_localState_aTemperatureLimits_HNHT_upper"
            ]

    def calc_reward(self) -> float:
        """
        Delegates reward calculation to RewardCalculator. Call from step() after state update.

        Parameters:
            return: reward (float)
        """

        return self.reward_calculator.calc_reward(
            state=self.state,
            previous_state=self.previous_state,
            n_steps=self.n_steps,
        )

    def render(self):
        # create episode dataframe
        self.episode_df = pd.DataFrame(self.state_log)

        # Flatten numpy arrays to scalars so that pandas methods work correctly
        self.episode_df = self.episode_df.map(lambda v: v.item() if isinstance(v, np.ndarray) and v.size == 1 else v)

        # Apply standard cleanup: time is not set in first row of state_log as it results from reset() and additional
        # state vars are not included
        self.episode_df["time"] = pd.to_datetime(self.episode_df["time"])
        self.episode_df.loc[0, "time"] = self.episode_df.loc[1, "time"] - timedelta(seconds=self.sampling_time)
        self.episode_df = self.episode_df.bfill().infer_objects(copy=False)
        self.episode_df["time"] = self.episode_df["time"].dt.strftime("%Y-%m-%d %H:%M:%S")  # render expects strings

        file_name_prefix = f"{self.run_info.name}_{self.n_episodes:03d}-{self.env_id:02d}"
        render_result = LiveEpisodeRenderer(self.series_results_path, self.sampling_time, self.episode_duration).render(
            self.episode_df, file_name_prefix, save_raw=True
        )

        self.episode_df = render_result.episode_df
        self.episode_evaluation_dict = render_result.episode_evaluation
        self.file_name_episode_df = render_result.file_names["episode"]
        self.file_name_episode_df_raw = render_result.file_names["episode_raw"]
        self.file_name_episode_df_real2sim = render_result.file_names["real2sim"]
        self.metric_file_name = render_result.file_names["evaluation"]
        self.metric_render_file_name = render_result.file_names["evaluation_pdf"]
        self.plot_file_name = render_result.file_names["plot"]

        maybe_render_mbc_bidding_plots_after_episode(
            series_results_path=self.series_results_path,
            config_run=self.run_info,
            file_name_prefix=file_name_prefix,
        )

    def action_masks(self) -> np.ndarray:
        """
        Mask for MultiDiscrete([3, 3, 3, 3]) = [CHP1, CHP2, Boiler, VSI]

        Flattened mask layout:
            [chp1_0, chp1_1, chp1_2,
            chp2_0, chp2_1, chp2_2,
            boiler_0, boiler_1, boiler_2,
            vsi_0, vsi_1, vsi_2]

        True = valid, False = invalid
        """
        assert isinstance(self.action_space_map, DRLAgentMultiDiscreteActionMap)

        mask = np.ones(12, dtype=bool)

        min_runtime_h = 3.0

        # Current on/off state
        chp1_on = bool(self.state["HNHT_CHP1System_CHP_bStatusOn"][0])
        chp2_on = bool(self.state["HNHT_CHP2System_CHP_bStatusOn"][0])

        # Current runtime in hours
        chp1_runtime = float(self.state["HNHT_CHP1System_CHP_runtime"])
        chp2_runtime = float(self.state["HNHT_CHP2System_CHP_runtime"])

        # Branch 0: CHP1 -> actions [0, 1, 2]
        if chp1_on and chp1_runtime < min_runtime_h:
            mask[0] = False  # off is invalid action

        # Branch 1: CHP2 -> actions [0, 1, 2]
        if chp2_on and chp2_runtime < min_runtime_h:
            mask[3] = False  # off is invalid action

        return mask
