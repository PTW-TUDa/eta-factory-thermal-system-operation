from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from eta_ctrl.config import ConfigRun
from eta_ctrl.envs import SimEnv, StateConfig
from eta_ctrl.util.type_annotations import TimeStep

if TYPE_CHECKING:
    from eta_ctrl.util.type_annotations import StepResult

from eta_factory_thermal_system_operation.common import metrics
from eta_factory_thermal_system_operation.eta_core.core_utils.action_maps import (
    AutomaticActionMap,
    BaseActionMap,
)
from eta_factory_thermal_system_operation.eta_core.core_utils.evaluation import EpisodeEvaluator
from eta_factory_thermal_system_operation.eta_core.core_utils.render import MetricRender, Plotter
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.plot_bidding_log import (
    maybe_render_mbc_bidding_plots_after_episode,
)

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

pd.set_option("future.no_silent_downcasting", True)

SECONDS_PER_HOUR = 3600


class ThreeNetworksCore(SimEnv):
    """
    ETA-Factory Three Networks Core Simulation Environment.

    Uses a constant zero reward and exports episode results locally.

    """

    # set info
    version = "v0"
    description = "Three Networks Core Simulation Environment"
    fmu_name = "eta_core"

    def __init__(  # noqa: PLR0913
        self,
        env_id: int,
        config_run: ConfigRun,  # config_run contains run_name, general_settings, path_settings, env_info
        verbose: int = 2,
        callback: Callable | None = None,
        *,
        sampling_time: float,
        episode_duration: TimeStep | str,
        action_space_map: str,
        state_config: StateConfig,
        fmu_parameters_path: str,
        hnht_buffer_storage_upper_init_range,
        hnht_buffer_storage_mid_init_range,
        hnht_buffer_storage_lower_init_range,
        hnht_vsi_storage_upper_init_range,
        hnht_vsi_storage_mid_init_range,
        hnht_vsi_storage_lower_init_range,
        hnlt_buffer_storage_upper_init_range: tuple[float, float],
        hnlt_buffer_storage_mid_init_range: tuple[float, float],
        hnlt_buffer_storage_lower_init_range: tuple[float, float],
        hnlt_hvfa_storage_upper_init_range: tuple[float, float],
        hnlt_hvfa_storage_mid_init_range: tuple[float, float],
        hnlt_hvfa_storage_lower_init_range: tuple[float, float],
        cn_buffer_storage_upper_init_range: tuple[float, float],
        cn_buffer_storage_mid_init_range: tuple[float, float],
        cn_buffer_storage_lower_init_range: tuple[float, float],
        cn_hvfa_storage_upper_init_range: tuple[float, float],
        cn_hvfa_storage_mid_init_range: tuple[float, float],
        cn_hvfa_storage_lower_init_range: tuple[float, float],
        consider_algorithm_permission: bool = False,
        **kwargs: Any,
    ):
        super().__init__(
            env_id=env_id,
            config_run=config_run,
            verbose=verbose,
            callback=callback,
            sampling_time=sampling_time,
            episode_duration=episode_duration,
            state_config=state_config,
            **kwargs,
        )

        # make variables readable class-wide
        self.hnht_buffer_storage_upper_init_range = hnht_buffer_storage_upper_init_range
        self.hnht_buffer_storage_mid_init_range = hnht_buffer_storage_mid_init_range
        self.hnht_buffer_storage_lower_init_range = hnht_buffer_storage_lower_init_range
        self.hnht_vsi_storage_upper_init_range = hnht_vsi_storage_upper_init_range
        self.hnht_vsi_storage_mid_init_range = hnht_vsi_storage_mid_init_range
        self.hnht_vsi_storage_lower_init_range = hnht_vsi_storage_lower_init_range
        self.hnlt_buffer_storage_upper_init_range = hnlt_buffer_storage_upper_init_range
        self.hnlt_buffer_storage_mid_init_range = hnlt_buffer_storage_mid_init_range
        self.hnlt_buffer_storage_lower_init_range = hnlt_buffer_storage_lower_init_range
        self.hnlt_hvfa_storage_upper_init_range = hnlt_hvfa_storage_upper_init_range
        self.hnlt_hvfa_storage_mid_init_range = hnlt_hvfa_storage_mid_init_range
        self.hnlt_hvfa_storage_lower_init_range = hnlt_hvfa_storage_lower_init_range
        self.cn_buffer_storage_upper_init_range = cn_buffer_storage_upper_init_range
        self.cn_buffer_storage_mid_init_range = cn_buffer_storage_mid_init_range
        self.cn_buffer_storage_lower_init_range = cn_buffer_storage_lower_init_range
        self.cn_hvfa_storage_upper_init_range = cn_hvfa_storage_upper_init_range
        self.cn_hvfa_storage_mid_init_range = cn_hvfa_storage_mid_init_range
        self.cn_hvfa_storage_lower_init_range = cn_hvfa_storage_lower_init_range

        self.consider_algorithm_permission = consider_algorithm_permission

        with Path.open(fmu_parameters_path, "r") as f:  # read json file for fmu params
            self.fmu_parameters = json.load(f)["fmu_parameters"]  # only access fmu_parameters

        # init episode statistics
        self.episode_df = pd.DataFrame()

        # define file name prefix
        self.file_name_prefix = f"{self.config_run.name}_{self.n_episodes:03d}-{self.env_id:02d}"

        # build final state_config
        self.state_config = state_config

        available_action_maps: dict[str, type[BaseActionMap]] = {
            "AutomaticActionMap": AutomaticActionMap,
        }

        if action_space_map in available_action_maps:
            self.action_space_map = available_action_maps[action_space_map](
                state_config_actions=self.state_config.actions
            )
            self.action_space = self.action_space_map.action_space
        else:
            raise ValueError(f"Action space class '{action_space_map}' is not in {available_action_maps}.")

    def step(self, action: np.ndarray) -> StepResult:
        """
        Apply the custom action mapping before advancing the simulation.
        """

        # get mapped action
        mapped_action = self.action_space_map.map_action(action)

        return super().step(action=mapped_action)

    def _actions_valid(self, action: np.ndarray | dict) -> None:
        """Overwrite base env method as it fails for custom action spaces.

        :param action: Actions taken by the agent.
        """
        pass

    def _step(self) -> StepResult:
        """
        Perform one time step and return its results.
        """
        # Keep the previous state for runtime tracking and simulation failure recovery.
        if not hasattr(self, "previous_state") or self.n_steps == 0:
            self.previous_state = {}

        # Perform simulation step via parent class
        _, terminated_simulation, truncated, info = super()._step()
        terminated = False

        # Check if sim step was successful, if not, terminated from super()._step() will return True
        if not terminated_simulation:
            # Check if state is in valid boundaries
            terminated = not StateConfig.within_abort_conditions(self.state_config, self.state)

            # Check for algorithm permission and terminate episode, if necessary
            if self.consider_algorithm_permission:
                terminated = terminated or not all(
                    self.state[f"Strategy_localState_bAlgorithmPermission_{network}"]
                    for network in ("HNHT", "HNLT", "CN")
                )

        else:
            # Restore the last available state after a failed simulation step.
            self.state = self.previous_state.copy()
            logger.info("Simulation step was not successful. Reset current state...")

        # Combine terminated checks and write to state
        terminated = terminated_simulation or terminated
        self.state["terminate_step"] = terminated

        # Calculate additional state information
        self._calc_additional_state_variables()

        # This environment uses a constant zero reward.
        reward = self.calc_reward()

        # Store current state for runtime tracking and simulation failure recovery.
        self.previous_state = self.state.copy()

        return reward, terminated, truncated, info

    def _calc_additional_state_variables(self):
        """
        This function calculates additional state variables, which are not available in the simulation model.

        """
        # HNHT_CHP1System_P_el and HNHT_CHP2System_P_el are already in kW, pumps are converted in state var definition

        # Consumption is positive, production is negative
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

        # Core net electrical power includes all modeled pumps and devices; CHP generation stays negative.
        # The factory scenario reference is separate because it may overlap these modeled loads.
        self.state["core_electricity_consumption"] = (
            self.state["hnht_electricity_consumption"]
            + self.state["HNHT_HNLT_HeatExchanger1System_PU215_P_el"]
            + self.state["HNHT_HNLT_HeatExchanger1System_PU315_P_el"]
            + self.state["HNHT_HNLT_HeatPump1System_P_el"]
            + self.state["HNHT_HNLT_HeatPump1System_PU242_P_el"]
            + self.state["HNHT_HNLT_HeatPump1System_PU_int_P_el"]
            + self.state["HNLT_HVFASystem_PU7x0_P_el"]
            + self.state["HNLT_HVFASystem_PUx05_P_el"]
            + self.state["HNLT_CN_HeatPump2System_P_el"]
            + self.state["HNLT_CN_HeatPump2System_PU_int_CN_P_el"]
            + self.state["HNLT_CN_HeatPump2System_PU_int_HNLT_P_el"]
            + self.state["CN_eChillerSystem_P_el"]
            + self.state["CN_eChillerSystem_PU138_P_el"]
            + self.state["CN_HVFASystem_PU7x0_P_el"]
            + self.state["CN_HVFASystem_PUx05_P_el"]
        )  # kW; all electrical inputs are already scaled in the state-variable CSV
        self.state["core_gas_consumption"] = self.state["hnht_gas_consumption"]

        # the target temperature in the HNHT is 55°C for building mode and 70 for production mode
        target_temperature = 70 if self.state["bProductionModeActivated"] else 55
        self.state["absolute_temperature_error"] = metrics.abs_temperature_error_heating_network(
            temperature=self.state["HNHT_localState_fUpperTemperature"], target_temperature=target_temperature
        )

        self.state["total_thermal_load"] = (
            self.state["HNHT_Consumer_WMZxxx_sensorState_fHeatFlowRate"]
            + self.state["HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate"]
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

        self._update_runtime(
            "HNHT_VSIStorageSystem_controlState_bStatusOn",
            "HNHT_VSIStorageSystem_runtime",
        )

    def _update_runtime(self, status_key: str, runtime_key: str) -> None:
        """Update runtime since last start (in hours)."""

        previous_runtime = self.previous_state.get(runtime_key, np.array([0.0]))

        if self.state[status_key][0]:
            self.state[runtime_key] = previous_runtime + self.sampling_time / SECONDS_PER_HOUR
        else:
            self.state[runtime_key] = np.array([0.0])

    def calc_reward(self) -> float:
        """Return zero; this environment does not define an optimization reward."""
        return 0.0

    def _reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Reset the internal state of the environment and return info dictionary.

        :param seed: The seed for initializing randomized components.
        :param options: Additional reset options.
        :return: Info dictionary.
        """
        # calulcate chp runtime as it is needed as agent observation
        self.state["HNHT_CHP1System_CHP_runtime"] = np.array([0.0])
        self.state["HNHT_CHP2System_CHP_runtime"] = np.array([0.0])
        self.state["total_thermal_load"] = np.array([0.0])

        # Set FMU parameters (must happen before parent _reset calls _init_simulator)
        self._set_fmu_params()

        return super()._reset(seed=seed, options=options)

    def _set_fmu_params(self) -> None:
        """Sample storage temperatures in Celsius, convert to Kelvin, and apply FMU overrides."""
        self.model_parameters = {
            "T_start_HNHT": 45 + 273.15,  # HNHT volumes outside buffer and VSI storage
        }

        # Keep the sampling order stable for reproducibility with existing seeds.
        storage_init_ranges = {
            "BufferHNHT_T_start_upper": self.hnht_buffer_storage_upper_init_range,
            "BufferHNHT_T_start_mid": self.hnht_buffer_storage_mid_init_range,
            "BufferHNHT_T_start_lower": self.hnht_buffer_storage_lower_init_range,
            "ActiveStorageHNHT_T_start_upper": self.hnht_vsi_storage_upper_init_range,
            "ActiveStorageHNHT_T_start_mid": self.hnht_vsi_storage_mid_init_range,
            "ActiveStorageHNHT_T_start_lower": self.hnht_vsi_storage_lower_init_range,
            "BufferHNLT_T_start_upper": self.hnlt_buffer_storage_upper_init_range,
            "BufferHNLT_T_start_mid": self.hnlt_buffer_storage_mid_init_range,
            "BufferHNLT_T_start_lower": self.hnlt_buffer_storage_lower_init_range,
            "ActiveStorageHNLT_T_start_upper": self.hnlt_hvfa_storage_upper_init_range,
            "ActiveStorageHNLT_T_start_mid": self.hnlt_hvfa_storage_mid_init_range,
            "ActiveStorageHNLT_T_start_lower": self.hnlt_hvfa_storage_lower_init_range,
            "BufferCN_T_start_upper": self.cn_buffer_storage_upper_init_range,
            "BufferCN_T_start_mid": self.cn_buffer_storage_mid_init_range,
            "BufferCN_T_start_lower": self.cn_buffer_storage_lower_init_range,
            "ActiveStorageCN_T_start_upper": self.cn_hvfa_storage_upper_init_range,
            "ActiveStorageCN_T_start_mid": self.cn_hvfa_storage_mid_init_range,
            "ActiveStorageCN_T_start_lower": self.cn_hvfa_storage_lower_init_range,
        }
        for parameter, init_range in storage_init_ranges.items():
            self.model_parameters[parameter] = self.np_random.uniform(*init_range) + 273.15

        self.model_parameters.update(self.fmu_parameters)

    def render(self):
        """Export simulation episode data, evaluation metrics, and plots."""

        # overwrite file name prefix
        self.file_name_prefix = f"{self.config_run.name}_{self.n_episodes:03d}-{self.env_id:02d}"

        self.render_name_ep_metrics = Path(f"{self.file_name_prefix}_episode_evaluation.pdf")
        self.file_name_ep_metrics = Path(f"{self.file_name_prefix}_episode_evaluation.json")
        self.plot_name_ep = Path(f"{self.file_name_prefix}_episode.png")

        self.episode_df = self._get_and_save_state_log()  # get episode df from state_log

        episode_evaluator = EpisodeEvaluator(
            path_results=self.series_results_path,
            episode_df=self.episode_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
        )
        metric_render = MetricRender(path_results=self.series_results_path)

        episode_evaluation_dict = episode_evaluator.evaluate_hnht_only_episode(save_name=self.file_name_ep_metrics)
        metric_render.render_hnht_only_evaluation_metrics(
            save_name=self.render_name_ep_metrics, episode_evaluation_dict=episode_evaluation_dict
        )

        episode_datetime_begin = self.scenario_manager.start_time + timedelta(
            seconds=self._scenario_offset * self.sampling_time
        )

        plotter = Plotter(
            path_results=self.series_results_path,
            episode_df=self.episode_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
            episode_datetime_begin=episode_datetime_begin,
        )
        plotter.render_core_sim_episode(save_name=self.plot_name_ep)

        maybe_render_mbc_bidding_plots_after_episode(
            series_results_path=self.series_results_path,
            config_run=self.config_run,
            file_name_prefix=self.file_name_prefix,
        )

    def _get_and_save_state_log(self) -> pd.DataFrame:
        """
        Build a DataFrame from the current state_log, clean it, save it to disk,
        and return it. Does not modify self.episode_df.
        """
        episode_df = pd.DataFrame(self.state_log)
        episode_df = episode_df.map(lambda v: v.item() if isinstance(v, np.ndarray) and v.size == 1 else v)
        episode_df = episode_df.bfill().infer_objects(copy=False)

        episode_df_file_name = (
            f"{self.config_run.name}_{str(self.n_episodes).zfill(3)}-{str(self.env_id).zfill(2)}_episode.csv"
        )

        file_path = Path(self.series_results_path) / episode_df_file_name

        episode_df.to_csv(
            path_or_buf=file_path,
            sep=";",
            decimal=",",
        )

        return episode_df
