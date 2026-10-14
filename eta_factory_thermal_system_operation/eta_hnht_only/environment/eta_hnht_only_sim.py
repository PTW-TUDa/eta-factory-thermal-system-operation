from __future__ import annotations

import copy
import logging
from collections import deque
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from eta_ctrl.config import RunInfo
from eta_ctrl.envs import SimEnv, StateConfig
from eta_ctrl.util.type_annotations import TimeStep

if TYPE_CHECKING:
    from eta_ctrl.util.type_annotations import StepResult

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
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils import metrics
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EpisodeResult
from eta_factory_thermal_system_operation.utils.evaluation_utils.sampling import (
    FmuParameters,
    FmuParameterSampler,
    StorageInitialization,
    StorageTemperatureSampler,
)
from eta_factory_thermal_system_operation.utils.rl_utils.trajectory_recorder import TrajectoryRecorder

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

pd.set_option("future.no_silent_downcasting", True)

SECONDS_PER_HOUR = 3600
FROM_W_TO_KW = 1e-3


STORAGE_TO_FMU = {
    "buffer_upper": "BufferStorage_T_start_upper",
    "buffer_mid": "BufferStorage_T_start_mid",
    "buffer_lower": "BufferStorage_T_start_lower",
    "vsi_upper": "VSIStorageSystem_T_start_upper",
    "vsi_mid": "VSIStorageSystem_T_start_mid",
    "vsi_lower": "VSIStorageSystem_T_start_lower",
}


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
        run_info: RunInfo,
        verbose: int = 2,
        callback: Callable | None = None,
        *,
        sampling_time: float,
        episode_duration: TimeStep | str,
        action_space_map: str,
        state_config: StateConfig,
        fmu_parameters: dict[str, Any],
        storage_initialization: dict[str, Any],
        episode_starts: dict[str, Any] | None = None,
        real_scenario_path: Path | None = None,
        consider_algorithm_permission: bool = False,
        reward_settings,
        constant_energy_prices: dict[str, float] | None = None,
        record_trajectory: bool = False,
        evaluate_rollouts: bool = False,
        save_evaluation_summary: bool = False,
        render_plots: bool = True,
        save_episode_csv: bool = True,
        **kwargs: Any,
    ):
        super().__init__(
            env_id=env_id,
            run_info=run_info,
            verbose=verbose,
            callback=callback,
            sampling_time=sampling_time,
            episode_duration=episode_duration,
            state_config=state_config,
            **kwargs,
        )

        # make variables readable class-wide
        self.real_scenario_path = real_scenario_path

        self.consider_algorithm_permission = consider_algorithm_permission
        self.reward_settings = reward_settings
        self.constant_energy_prices = constant_energy_prices
        self.record_trajectory = record_trajectory
        self.evaluate_rollouts = evaluate_rollouts

        self.storage_sampler = StorageTemperatureSampler(
            StorageInitialization.from_dict(storage_initialization), HNHT_ROOT, set(STORAGE_TO_FMU)
        )
        self.fmu_sampler = FmuParameterSampler(FmuParameters(**fmu_parameters), HNHT_ROOT)
        self.evaluation_episode_context: dict[str, Any] = {}
        self.sequential_n_environments = self._sequential_start_workers(episode_starts)

        # init episode statistics
        self.episode_df = pd.DataFrame()

        # define file name prefix
        self.file_name_prefix = f"{self.run_info.name}_{self.n_episodes:03d}-{self.env_id:02d}"

        # build final state_config
        self.state_config = state_config

        # init wandb summaries
        # use a maximum len as it might be not cleared without a callback
        self.wandb_episode_summaries = deque(maxlen=100)
        self.save_evaluation_summary = save_evaluation_summary
        self.render_plots = render_plots
        self.save_episode_csv = save_episode_csv
        self._completed_episode_metrics: tuple[int, dict[str, Any]] | None = None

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

        if (terminated or truncated) and self.save_evaluation_summary:
            self._save_completed_episode_evaluation()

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

    def _sequential_start_workers(self, episode_starts: dict[str, Any] | None) -> int | None:
        """Validate optional sequential episode starts; return the worker count used for window indices."""
        if episode_starts is None or episode_starts.get("method", "eta_ctrl") == "eta_ctrl":
            return None
        if episode_starts.get("method") != "sequential":
            raise ValueError(f"Unknown episode start method: {episode_starts.get('method')!r}.")
        if self.scenario_manager is None or self.scenario_manager.use_random_time_slice:
            raise ValueError("Sequential episode starts require scenario data and use_random_time_slice: false.")
        n_environments = int(episode_starts.get("n_environments", 0))
        if n_environments < 1:
            raise ValueError("Sequential episode starts require a positive n_environments.")
        return n_environments

    def _sequential_episode_offset(self) -> int:
        """Start row of this episode's non-overlapping window, counted from scenario_time_begin.

        Worker ``env_id`` (1-based) plays windows ``env_id - 1``, ``env_id - 1 + n_environments``, ...
        The vectorizer's automatic reset after the final episode wraps to an earlier window; that
        extra episode is not part of the requested evaluation.
        """
        manager = self.scenario_manager
        n_windows = (manager.total_df_length - manager.scenario_steps) // self.n_episode_steps + 1
        window = self.n_episodes * self.sequential_n_environments + self.env_id - 1
        if window >= n_windows:
            logger.debug("Episode window %s exceeds the %s available windows; wrapping.", window, n_windows)
            window %= n_windows
        return window * self.n_episode_steps

    def set_scenario_state(self, reset: bool = False) -> None:
        """Use sequential episode windows when configured; otherwise keep ETA Ctrl's time selection."""
        if reset and self.sequential_n_environments is not None:
            self._scenario_offset = self._sequential_episode_offset()
            reset = False
        super().set_scenario_state(reset=reset)

    def _initialize_derived_state_variables(self) -> None:
        """Make derived observations available before the first environment step."""
        self.state["HNHT_CHP1System_CHP_runtime"] = np.array([0.0])
        self.state["HNHT_CHP2System_CHP_runtime"] = np.array([0.0])
        self.state["total_thermal_load"] = np.array([0.0])
        self.state["hnht_electricity_consumption"] = np.array([0.0])
        self.state["hnht_gas_consumption"] = np.array([0.0])

    def _set_fmu_params(self):
        """Sample episode initialization and map storage temperatures to FMU Kelvin inputs."""
        storage = self.storage_sampler.sample(self.np_random)
        parameters = self.fmu_sampler.sample(self.np_random)
        self.model_parameters = {
            "T_start": 318.15,  # 45 degC in Kelvin for volumes other than the storages
            **{STORAGE_TO_FMU[name]: value for name, value in storage.to_kelvin().items()},
            **parameters,
        }
        self.evaluation_episode_context = {
            "storage_source": storage.source,
            "initial_temperatures_degC": storage.temperatures,
            "fmu_parameters": parameters,
        }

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

    def _episode_context(self) -> dict[str, Any]:
        """Capture initialization and timing before auto-reset replaces episode state."""
        episode_start = self.scenario_manager.start_time + timedelta(seconds=self._scenario_offset * self.sampling_time)
        return {
            **self.evaluation_episode_context,
            "episode_start_time": episode_start.isoformat(),
            "completion_step": self.n_steps_longtime + self.n_steps,
            "episode_steps": self.n_steps,
        }

    def _evaluation_summary(self, episode_df: pd.DataFrame, metrics: dict[str, Any]) -> dict[str, Any]:
        """Combine unchanged episode KPIs with sums of every reward term."""
        evaluation_summary = copy.deepcopy(metrics)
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
            if source_key in episode_df.columns:
                evaluation_summary[target_key] = float(episode_df[source_key].sum())
            else:
                logger.warning("'%s' not found in episode_df.", source_key)
        return evaluation_summary

    def _save_completed_episode_evaluation(self) -> None:
        """Save one permanent result per completion, independently of rendering."""
        self.file_name_prefix = f"{self.run_info.name}_{self.n_episodes:03d}-{self.env_id:02d}"
        episode_df = self._get_and_save_state_log()
        evaluator = EpisodeEvaluator(
            path_results=self.series_results_path,
            episode_df=episode_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
            episode_steps=self.n_steps,
        )
        metrics = evaluator.evaluate_hnht_only_episode()
        self._completed_episode_metrics = (self.n_episodes, metrics)
        EpisodeResult(
            episode=self.n_episodes,
            environment=self.env_id,
            context=self._episode_context(),
            metrics=self._evaluation_summary(episode_df, metrics),
        ).save(Path(self.series_results_path) / f"{self.file_name_prefix}_episode_result.json")

    def render(self):
        """Function to render episode results after evaluation."""
        if not self.render_plots:
            return

        # overwrite file name prefix
        self.file_name_prefix = f"{self.run_info.name}_{self.n_episodes:03d}-{self.env_id:02d}"

        self.render_name_ep_metrics = Path(f"{self.file_name_prefix}_episode_evaluation.pdf")
        self.render_name_sim2real_metrics = Path(f"{self.file_name_prefix}_episode_sim2real_evaluation.pdf")
        self.file_name_ep_metrics = Path(f"{self.file_name_prefix}_episode_evaluation.json")
        self.file_name_sim2real_metrics = Path(f"{self.file_name_prefix}_episode_evaluation_sim2real.json")
        self.plot_name_ep = Path(f"{self.file_name_prefix}_episode.png")
        self.plot_name_sim2real = Path(f"{self.file_name_prefix}_episode_real2sim.png")
        self.plot_name_sim2real_min = Path(f"{self.file_name_prefix}_episode_real2sim_min.svg")

        self.episode_df = self._get_and_save_state_log(save_csv=not self.save_evaluation_summary)

        episode_evaluator = EpisodeEvaluator(
            path_results=self.series_results_path,
            episode_df=self.episode_df,
            sampling_time=self.sampling_time,
            episode_duration=self.episode_duration,
            episode_steps=self.n_steps,
        )
        metric_render = MetricRender(path_results=self.series_results_path)

        if self._completed_episode_metrics is not None and self._completed_episode_metrics[0] == self.n_episodes:
            episode_evaluation_dict = self._completed_episode_metrics[1]
        else:
            episode_evaluation_dict = episode_evaluator.evaluate_hnht_only_episode(
                save_name=None if self.save_evaluation_summary else self.file_name_ep_metrics
            )
        metric_render.render_hnht_only_evaluation_metrics(
            save_name=self.render_name_ep_metrics, episode_evaluation_dict=episode_evaluation_dict
        )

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
            run_info=self.run_info,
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

    def _get_and_save_state_log(self, *, save_csv: bool = True) -> pd.DataFrame:
        """
        Build a DataFrame from the current state_log, clean it, save it to disk,
        and return it. Does not modify self.episode_df.
        """
        episode_df = pd.DataFrame(self.state_log)
        episode_df = episode_df.map(lambda v: v.item() if isinstance(v, np.ndarray) and v.size == 1 else v)
        episode_df = episode_df.bfill().infer_objects(copy=False)

        episode_df_file_name = (
            f"{self.run_info.name}_{str(self.n_episodes).zfill(3)}-{str(self.env_id).zfill(2)}_episode.csv"
        )

        file_path = Path(self.series_results_path) / episode_df_file_name

        if save_csv and self.save_episode_csv:
            episode_df.to_csv(path_or_buf=file_path, sep=";", decimal=",")

        return episode_df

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
