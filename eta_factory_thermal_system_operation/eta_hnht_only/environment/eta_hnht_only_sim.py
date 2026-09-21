from __future__ import annotations

import copy
import json
import logging
from collections import deque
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
from eta_factory_thermal_system_operation.drl_utils.trajectory_recorder import TrajectoryRecorder
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.plot_bidding_log import (
    maybe_render_mbc_bidding_plots_after_episode,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    AutomaticActionMap,
    BaseActionMap,
    DRLAgentContinuousActionMap,
    DRLAgentDiscreteActionMap,
    DRLAgentMultiDiscreteActionMap,
    MPCActionMap,
    RuleBasedActionMap,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.evaluation import EpisodeEvaluator
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.render import MetricRender, Plotter
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.reward_calculation import RewardCalculator

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

pd.set_option("future.no_silent_downcasting", True)

SECONDS_PER_HOUR = 3600
FROM_W_TO_KW = 1e-3


class HeatingNetworkHighTemperature(SimEnv):
    """
    ETA-Factory Heating Network High Temperature (HNHT) environment class from BaseEnvSim.

    """

    # set info
    version = "v0"
    description = "Heating Network High Temperature Simulation Environment"
    fmu_name = "eta_hnht_only"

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
        real_scenario_path: Path | None = None,
        buffer_storage_upper_init_range,
        buffer_storage_mid_init_range,
        buffer_storage_lower_init_range,
        vsi_storage_upper_init_range,
        vsi_storage_mid_init_range,
        vsi_storage_lower_init_range,
        consider_algorithm_permission: bool = False,
        reward_settings,
        constant_energy_prices: dict[str, float] | None = None,
        record_trajectory: bool = False,
        evaluate_rollouts: bool = False,
        save_wandb_summary_on_render: bool = False,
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
        self.real_scenario_path = real_scenario_path

        self.buffer_storage_upper_init_range = buffer_storage_upper_init_range
        self.buffer_storage_mid_init_range = buffer_storage_mid_init_range
        self.buffer_storage_lower_init_range = buffer_storage_lower_init_range
        self.vsi_storage_upper_init_range = vsi_storage_upper_init_range
        self.vsi_storage_mid_init_range = vsi_storage_mid_init_range
        self.vsi_storage_lower_init_range = vsi_storage_lower_init_range

        self.consider_algorithm_permission = consider_algorithm_permission
        self.reward_settings = reward_settings
        self.constant_energy_prices = constant_energy_prices
        self.record_trajectory = record_trajectory
        self.evaluate_rollouts = evaluate_rollouts

        with Path.open(fmu_parameters_path, "r") as f:  # read json file for fmu params
            self.fmu_parameters = json.load(f)["fmu_parameters"]  # only access fmu_parameters

        # init episode statistics
        self.episode_df = pd.DataFrame()

        # define file name prefix
        self.file_name_prefix = f"{self.config_run.name}_{self.n_episodes:03d}-{self.env_id:02d}"

        # build final state_config
        self.state_config = state_config

        # init wandb summaries
        # use a maximum len as it might be not cleared without a callback
        self.wandb_episode_summaries = deque(maxlen=100)
        self.save_wandb_summary_on_render = save_wandb_summary_on_render

        available_action_maps: dict[str, type[BaseActionMap]] = {
            "AutomaticActionMap": AutomaticActionMap,
            "RuleBasedActionMap": RuleBasedActionMap,
            "DRLAgentContinuousActionMap": DRLAgentContinuousActionMap,
            "DRLAgentDiscreteActionMap": DRLAgentDiscreteActionMap,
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

        # create instance of trajectory recorder if activated
        if self.record_trajectory:
            self.trajectory_recorder = TrajectoryRecorder(
                save_path_traj=self.series_results_path,
                metadata={"action_map": type(self.action_space_map).__name__},
            )

        self.reward_calculator = RewardCalculator(
            sampling_time=self.sampling_time,
            reward_settings=self.reward_settings,
        )

    def step(self, action: np.ndarray) -> StepResult:
        """
        Overwriting the step() from BaseEnv to use custom action space and record trajectory data.
        """

        if self.record_trajectory:
            recorded_observation = copy.deepcopy(self.get_observations())

        # get mapped action
        mapped_action = self.action_space_map.map_action(action)

        observation, reward, terminated, truncated, info = super().step(action=mapped_action)

        if self.record_trajectory:
            self.trajectory_recorder.record_transition(
                observation=recorded_observation,
                action=action,
                reward=reward,
                next_observation=self.get_observations(),
                terminated=terminated,
                truncated=truncated,
            )

        return observation, reward, terminated, truncated, info

    def _actions_valid(self, action: np.ndarray | dict) -> None:
        """Overwrite base env method as it fails for custom action spaces.

        :param action: Actions taken by the agent.
        """
        pass

    def _step(self) -> StepResult:
        """
        Perform one time step and return its results.
        """
        # Save current state as previous state for next step's reward calculation
        # (this will be the state from the PREVIOUS step, before reset_state cleared it)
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
                terminated = terminated or not self.state["Strategy_localState_bAlgorithmPermission_HNHT"]

        else:
            # Set state to previous state to allow reward calculation
            self.state = self.previous_state.copy()
            logger.info("Simulation step was not successful. Reset current state...")

        # Combine terminated checks and write to state
        terminated = terminated_simulation or terminated
        self.state["terminate_step"] = terminated

        # Calculate additional state information
        self._apply_constant_energy_prices()
        self._calc_additional_state_variables()

        # Calculate reward (uses self.previous_state for comparison)
        reward = self.calc_reward()

        # Store current state for reward calculation
        self.previous_state = self.state.copy()

        return reward, terminated, truncated, info

    def _apply_constant_energy_prices(self) -> None:
        if self.constant_energy_prices is None:
            return
        state_keys = {
            "electricity_eur_per_kwh": "price_electricity_00h",
            "fuel_eur_per_kwh": "price_gas_00h",
            "feed_in_eur_per_kwh": "feed_in_tariff",
            "self_consumption_eur_per_kwh": "chp_remuneration_self_consumption",
        }
        missing = set(state_keys).difference(self.constant_energy_prices)
        if missing:
            raise ValueError(f"constant_energy_prices is missing {sorted(missing)}")
        for price_key, state_key in state_keys.items():
            self.state[state_key] = float(self.constant_energy_prices[price_key])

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
        self._initialize_derived_state_variables()

        # Evaluate previous episode from state_log_longtime if evaluation should be happening on rollouts
        if self.n_episodes > 0 and self.evaluate_rollouts:  # skip first initial reset
            self._evaluate_rollout()

        if self.record_trajectory:
            file_name = Path(f"{self.file_name_prefix}_episode_trajectory.npz")

            self.trajectory_recorder.reset(file_name=file_name)

        # Set FMU parameters (must happen before parent _reset calls _init_simulator)
        self._set_fmu_params()

        info = super()._reset(seed=seed, options=options)
        self._apply_constant_energy_prices()
        return info

    def _initialize_derived_state_variables(self) -> None:
        """Make derived observations available before the first environment step."""
        self.state["HNHT_CHP1System_CHP_runtime"] = np.array([0.0])
        self.state["HNHT_CHP2System_CHP_runtime"] = np.array([0.0])
        self.state["total_thermal_load"] = np.array([0.0])
        self.state["hnht_electricity_consumption"] = np.array([0.0])
        self.state["hnht_gas_consumption"] = np.array([0.0])

    def _set_fmu_params(self):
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

    def _get_latest_state_log_longtime(self) -> pd.DataFrame | None:
        """Build a cleaned DataFrame from the latest stored episode log in state_log_longtime.

        Returns:
            pd.DataFrame if available, otherwise None.
        """
        if not self.state_log_longtime:
            logger.warning("No episode data available in state_log_longtime.")
            return None

        latest_episode_log = self.state_log_longtime[-1]
        if not latest_episode_log:
            logger.warning("Latest episode log is empty.")
            return None

        episode_df = pd.DataFrame(latest_episode_log)

        episode_df = episode_df.map(lambda v: v.item() if isinstance(v, np.ndarray) and v.size == 1 else v)

        return episode_df.bfill().infer_objects(copy=False)

    def _evaluate_rollout(self):
        # Create DataFrame from state_log_longtime as state_log is already cleared
        latest_episode_log_df = self._get_latest_state_log_longtime()
        if latest_episode_log_df is None:
            return

        episode_evaluator = EpisodeEvaluator(
            path_results=self.series_results_path,
            episode_df=latest_episode_log_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
        )

        episode_evaluation_dict = episode_evaluator.evaluate_hnht_only_episode()

        self.wandb_episode_summaries.append(copy.deepcopy(episode_evaluation_dict))

    def pop_wandb_episode_summaries(self) -> list[dict]:
        items = list(self.wandb_episode_summaries)
        self.wandb_episode_summaries.clear()
        return items

    def render(self):
        """Function to render episode results after evaluation."""

        # overwrite file name prefix
        self.file_name_prefix = f"{self.config_run.name}_{self.n_episodes:03d}-{self.env_id:02d}"

        self.render_name_ep_metrics = Path(f"{self.file_name_prefix}_episode_evaluation.pdf")
        self.render_name_sim2real_metrics = Path(f"{self.file_name_prefix}_episode_sim2real_evaluation.pdf")
        self.file_name_ep_metrics = Path(f"{self.file_name_prefix}_episode_evaluation.json")
        self.file_name_sim2real_metrics = Path(f"{self.file_name_prefix}_episode_evaluation_sim2real.json")
        self.plot_name_ep = Path(f"{self.file_name_prefix}_episode.png")
        self.plot_name_sim2real = Path(f"{self.file_name_prefix}_episode_real2sim.png")
        self.plot_name_sim2real_min = Path(f"{self.file_name_prefix}_episode_real2sim_min.svg")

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

        if self.save_wandb_summary_on_render:
            # Create a copy so original evaluation dict is not modified
            wandb_summary = copy.deepcopy(episode_evaluation_dict)

            # Map episode_df column names to summary key names
            reward_key_mapping = {
                "electricity_costs": "reward_electricity_costs",
                "remuneration_feed_in": "reward_remuneration_feed_in",
                "remuneration_self_consumption": "reward_remuneration_self_consumption",
                "gas_costs": "reward_gas_costs",
                "maintenance_costs": "reward_maintenance_costs",
                "temperature_costs": "reward_temperature_costs",
                "switching_costs": "reward_switching_costs",
                "runtime_violation_costs": "reward_runtime_violation_costs",
                "termination_costs": "reward_termination_costs",
                "reward_total": "reward_total",
            }

            # Add aggregated reward metrics (sum over episode)
            for source_key, target_key in reward_key_mapping.items():
                if source_key in self.episode_df.columns:
                    wandb_summary[target_key] = float(self.episode_df[source_key].sum())
                else:
                    logger.warning("'%s' not found in episode_df.", source_key)

            # Save summary
            self._save_wandb_summary(wandb_summary=wandb_summary)

        if self.real_scenario_path is not None:
            episode_sim2real_gap_dict = episode_evaluator.evaluate_hnht_only_sim2real_gap(
                real_scenario_path=self.real_scenario_path, save_name=self.file_name_sim2real_metrics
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
        plotter.render_hnht_only_sim_episode(save_name=self.plot_name_ep)

        maybe_render_mbc_bidding_plots_after_episode(
            series_results_path=self.series_results_path,
            config_run=self.config_run,
            file_name_prefix=self.file_name_prefix,
        )

        if self.real_scenario_path is not None:
            plotter.render_hnht_only_real2sim(
                save_name=self.plot_name_sim2real, real_scenario_path=self.real_scenario_path
            )
            plotter.render_minimal_hnht_only_real2sim(
                save_name=self.plot_name_sim2real_min, real_scenario_path=self.real_scenario_path
            )
            metric_render.render_hnht_only_evaluation_metrics(
                save_name=self.render_name_sim2real_metrics,
                episode_evaluation_dict=episode_sim2real_gap_dict,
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

    def _save_wandb_summary(self, wandb_summary: dict[str, Any]) -> None:
        """
        Write current logs to results path.
        This function does not use the prefix, so it overwrites the wandb summary.
        """
        save_path = Path(self.series_results_path) / f"{self.config_run.name}_wandb_summary.json"
        try:
            with Path.open(save_path, "w") as f:
                json.dump(wandb_summary, f, indent=4, sort_keys=True)
        except Exception:
            logger.exception("Failed to save wandb summary.")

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
        chp1_runtime = float(self.state["HNHT_CHP1System_CHP_runtime"][0])
        chp2_runtime = float(self.state["HNHT_CHP2System_CHP_runtime"][0])

        # Branch 0: CHP1 -> actions [0, 1, 2]
        if chp1_on and chp1_runtime < min_runtime_h:
            mask[0] = False  # off is invalid action

        # Branch 1: CHP2 -> actions [0, 1, 2]
        if chp2_on and chp2_runtime < min_runtime_h:
            mask[3] = False  # off is invalid action

        return mask
