import json
import logging
from pathlib import Path
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.evaluation import EpisodeEvaluator

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600


class RewardCalculator:
    """
    Calculates step rewards for reinforcement learning agents.
    All costs are in € (positive values); the final reward is negated
    since agents optimise for maximum reward.
    """

    REQUIRED_STATE_KEYS = frozenset(
        {
            "HNHT_CHP1System_P_el",
            "HNHT_CHP2System_P_el",
            "hnht_electricity_consumption",
            "eta_without_hnht_electric_power",
            "price_electricity_00h",
            "feed_in_tariff",
            "chp_remuneration_self_consumption",
            "price_gas_00h",
            "hnht_gas_consumption",
            "HNHT_CHP1System_CHP_bStatusOn",
            "HNHT_CHP2System_CHP_bStatusOn",
            "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
            "HNHT_VSIStorageSystem_controlState_bStatusOn",
            "HNHT_VSIStorageSystem_localState_bLoading",
            "absolute_temperature_error",
            "Strategy_localState_bAlgorithmPermission_HNHT",
        }
    )

    REQUIRED_REWARD_SETTINGS_KEYS = frozenset(
        {
            "chp1_maintenance_costs",
            "chp2_maintenance_costs",
            "temperature_costs",
            "chp1_switching_costs",
            "chp2_switching_costs",
            "CondensingBoiler_switching_costs",
            "vsi_storage_switching_costs",
            "termination_costs",
        }
    )

    def __init__(self, sampling_time: float, reward_settings: dict[str, float]) -> None:
        self.sampling_time = sampling_time
        self.reward_settings = reward_settings

        path = Path("eta_factory_thermal_system_operation/eta_hnht_only/data/eta_hnht_only_system.json")
        with path.open() as file:
            self.hnht_only_system_data = json.load(file)

    def check_required_inputs(self, state: dict, previous_state: dict, n_steps: int) -> bool:
        missing_state = self.REQUIRED_STATE_KEYS - state.keys()
        missing_reward_settings = self.REQUIRED_REWARD_SETTINGS_KEYS - self.reward_settings.keys()

        missing_previous_state = set()
        if n_steps > 0:
            missing_previous_state = self.REQUIRED_STATE_KEYS - previous_state.keys()

        if missing_state or missing_previous_state or missing_reward_settings:
            logger.info(
                "Missing keys for reward calculation. "
                "Missing state keys: %s | Missing previous state keys: %s | Missing settings keys: %s",
                missing_state,
                missing_previous_state,
                missing_reward_settings,
            )
            return False

        return True

    @staticmethod
    def _switch_cost(old_value: float, new_value: float, penalty: float) -> float:
        """Returns penalty when a binary signal transitions across zero, else 0."""
        crossed_zero = (old_value <= 0 < new_value) or (new_value <= 0 < old_value)
        return penalty if crossed_zero else 0.0

    @staticmethod
    def _switch_on_cost(old_value: float, new_value: float, penalty: float) -> float:
        """Returns penalty when signal switches from OFF (<=0) to ON (>0)."""
        return penalty if (old_value <= 0 < new_value) else 0.0

    @staticmethod
    def _switch_off_cost(old_value: float, new_value: float, penalty: float) -> float:
        """Returns penalty when signal switches from ON (>0) to OFF (<=0)."""
        return penalty if (new_value <= 0 < old_value) else 0.0

    def _calc_electricity_costs(self, state: dict) -> None:
        (
            state["electricity_costs"],
            state["remuneration_feed_in"],
            state["remuneration_self_consumption"],
        ) = EpisodeEvaluator.calc_energy_costs(
            sampling_time=self.sampling_time,
            p_chp=state["HNHT_CHP1System_P_el"] + state["HNHT_CHP2System_P_el"],
            p_hnht=state["hnht_electricity_consumption"],
            p_eta_without_hnht=state["eta_without_hnht_electric_power"],
            c_el_price=state["price_electricity_00h"],
            c_feed_in_tariff=state["feed_in_tariff"],
            c_self_consumption_remuneration=state["chp_remuneration_self_consumption"],
        )

    def _calc_gas_costs(self, state: dict) -> None:
        state["gas_costs"] = (
            state["price_gas_00h"] * state["hnht_gas_consumption"] * self.sampling_time / SECONDS_PER_HOUR
        )

    def _calc_maintenance_costs(self, state: dict) -> None:
        state["maintenance_costs"] = (
            self.reward_settings["chp1_maintenance_costs"]
            * state["HNHT_CHP1System_CHP_bStatusOn"]
            * self.sampling_time
            / SECONDS_PER_HOUR
        ) + (
            self.reward_settings["chp2_maintenance_costs"]
            * state["HNHT_CHP2System_CHP_bStatusOn"]
            * self.sampling_time
            / SECONDS_PER_HOUR
        )

    def _calc_temperature_costs(self, state: dict) -> None:
        """
        Calculate and store quadratic temperature deviation cost.
        The total temperature cost consists of two components:

            1. Upper temperature deviation:
            Penalizes the squared absolute temperature error (e.g., deviation from a target temperature).

            2. Lower storage temperature upper-bound violation:
            Applies an additional quadratic penalty if the lower storage temperature
            exceeds a defined threshold (65°C). No penalty is applied if the temperature
            is below or equal to the threshold.
        """
        upper_temp_costs = self.reward_settings["temperature_costs"] * state["absolute_temperature_error"] ** 2

        lower_temp_threshold = 65
        abs_lower_temp_error = -min(0, lower_temp_threshold - state["HNHT_localState_fLowerTemperature"])
        lower_temp_costs = self.reward_settings["temperature_costs"] * abs_lower_temp_error**2

        state["temperature_costs"] = upper_temp_costs + lower_temp_costs

    def _runtime_violation_costs(self, state: dict, previous_state: dict, n_steps: int) -> None:
        """Calculate runtime violation costs when a CHP is switched off too early.

        CHP runtimes are accumulated by the environments in hours, increasing by
        ``sampling_time / 3600`` for every timestep that a CHP is on. They can
        therefore be compared directly with the minimum runtime in hours and
        remain correct for different experiment sampling times.

        Optional settings chp{1,2}_runtime_violation_costs default to 0 (e.g. MBC configs).
        If CHP runtime is not in previous_state, violation terms are skipped (e.g. DRL keeps full state).
        """
        if n_steps == 0:
            state["runtime_violation_costs"] = 0.0
            return

        chp1_runtime_violation_costs = float(self.reward_settings.get("chp1_runtime_violation_costs", 0.0))
        chp2_runtime_violation_costs = float(self.reward_settings.get("chp2_runtime_violation_costs", 0.0))
        if chp1_runtime_violation_costs == 0.0 and chp2_runtime_violation_costs == 0.0:
            state["runtime_violation_costs"] = 0.0
            return

        chp1_min_runtime = self.hnht_only_system_data["chp1"]["min_runtime"]["value"]
        chp2_min_runtime = self.hnht_only_system_data["chp2"]["min_runtime"]["value"]

        def _scalar(d: dict, key: str) -> float:
            return float(np.asarray(d[key]).squeeze())

        runtime_violation_costs = 0.0
        if (
            chp1_runtime_violation_costs > 0.0
            and "HNHT_CHP1System_CHP_runtime" in previous_state
            and _scalar(state, "HNHT_CHP1System_CHP_bStatusOn")
            < _scalar(previous_state, "HNHT_CHP1System_CHP_bStatusOn")
            and _scalar(previous_state, "HNHT_CHP1System_CHP_runtime") < chp1_min_runtime
        ):
            runtime_violation_costs += chp1_runtime_violation_costs

        if (
            chp2_runtime_violation_costs > 0.0
            and "HNHT_CHP2System_CHP_runtime" in previous_state
            and _scalar(state, "HNHT_CHP2System_CHP_bStatusOn")
            < _scalar(previous_state, "HNHT_CHP2System_CHP_bStatusOn")
            and _scalar(previous_state, "HNHT_CHP2System_CHP_runtime") < chp2_min_runtime
        ):
            runtime_violation_costs += chp2_runtime_violation_costs

        state["runtime_violation_costs"] = runtime_violation_costs

    def _calc_switch_on_costs(self, state: dict, previous_state: dict, n_steps: int) -> None:
        if n_steps == 0:
            state["switching_costs"] = 0.0
            return

        state["switching_costs"] = (
            self._switch_on_cost(
                previous_state["HNHT_CHP1System_CHP_bStatusOn"],
                state["HNHT_CHP1System_CHP_bStatusOn"],
                self.reward_settings["chp1_switching_costs"],
            )
            + self._switch_on_cost(
                previous_state["HNHT_CHP2System_CHP_bStatusOn"],
                state["HNHT_CHP2System_CHP_bStatusOn"],
                self.reward_settings["chp2_switching_costs"],
            )
            + self._switch_on_cost(
                previous_state["HNHT_CondensingBoilerSystem_controlState_bStatusOn"],
                state["HNHT_CondensingBoilerSystem_controlState_bStatusOn"],
                self.reward_settings["CondensingBoiler_switching_costs"],
            )
            + self._switch_on_cost(
                previous_state["HNHT_VSIStorageSystem_controlState_bStatusOn"],
                state["HNHT_VSIStorageSystem_controlState_bStatusOn"],
                self.reward_settings["vsi_storage_switching_costs"],
            )
            + self._switch_on_cost(
                previous_state["HNHT_VSIStorageSystem_localState_bLoading"],
                state["HNHT_VSIStorageSystem_localState_bLoading"],
                self.reward_settings["vsi_storage_switching_costs"],
            )
        )

    def _calc_termination_costs(self, state: dict, previous_state: dict, n_steps: int) -> None:
        """Apply termination costs once when algorithm permission becomes unavailable.

        An episode may continue after permission is withdrawn (for example when
        ``consider_algorithm_permission`` is false). In that case, charging the
        cost on every following step would make the penalty depend on how long
        the violation happens to last. A new continuous permission violation is
        therefore charged only on its first step.
        """
        permission_withdrawn = not bool(np.asarray(state["Strategy_localState_bAlgorithmPermission_HNHT"]).squeeze())
        previous_permission = (
            bool(np.asarray(previous_state["Strategy_localState_bAlgorithmPermission_HNHT"]).squeeze())
            if n_steps > 0
            else True
        )
        state["termination_costs"] = (
            self.reward_settings["termination_costs"] if permission_withdrawn and previous_permission else 0.0
        )

    def calc_reward(
        self,
        state: dict[str, Any],
        previous_state: dict[str, Any],
        n_steps: int,
    ) -> float:
        """
        Calulcate rewards and updates outer state. Returns the negative total reward.
        """
        if not self.check_required_inputs(state, previous_state, n_steps):
            return 0.0

        self._calc_electricity_costs(state)
        self._calc_gas_costs(state)
        self._calc_maintenance_costs(state)
        self._calc_switch_on_costs(state, previous_state, n_steps)
        self._calc_temperature_costs(state)
        self._runtime_violation_costs(state, previous_state, n_steps)
        self._calc_termination_costs(state, previous_state, n_steps)

        state["reward_total"] = (
            state["electricity_costs"]
            + state["remuneration_feed_in"]
            + state["remuneration_self_consumption"]
            + state["gas_costs"]
            + state["maintenance_costs"]
            + state["temperature_costs"]
            + state["switching_costs"]
            + state["runtime_violation_costs"]
            + state["termination_costs"]
        )

        val = state["reward_total"]
        return float(-np.asarray(val).reshape(-1)[0])
