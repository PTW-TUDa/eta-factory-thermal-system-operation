import logging
from dataclasses import dataclass, field

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.evaluation import EpisodeEvaluator

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600


@dataclass
class RewardCalculator:
    """
    Calculates step rewards for reinforcement learning agents.
    All costs are in € (positive values); the final reward is negated
    since agents optimise for maximum reward.
    """

    sampling_time: float
    reward_settings: dict
    state: dict = field(default_factory=dict)
    previous_state: dict = field(default_factory=dict)
    n_steps: int = 0

    REQUIRED_STATE_KEYS: frozenset = frozenset(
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

    REQUIRED_REWARD_SETTINGS_KEYS: frozenset = frozenset(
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

    def check_state_variables(self) -> bool:
        missing_state = self.REQUIRED_STATE_KEYS - self.state.keys()
        missing_settings = self.REQUIRED_REWARD_SETTINGS_KEYS - self.reward_settings.keys()

        if missing_state or missing_settings:
            logger.info(
                "Missing state keys for reward calculation. "
                "Assuming reward 0. Missing keys: %s | Missing settings keys: %s",
                missing_state,
                missing_settings,
            )
            return False
        return True

    @staticmethod
    def _switch_cost(u_old: float, u_new: float, penalty: float) -> float:
        """Returns `penalty` when a binary signal transitions across zero, else 0."""
        crossed_zero = (u_old <= 0 < u_new) or (u_new <= 0 < u_old)
        return penalty if crossed_zero else 0.0

    def _calc_electricity_costs(self) -> None:
        s = self.state
        (
            s["electricity_costs"],
            s["remuneration_feed_in"],
            s["remuneration_self_consumption"],
        ) = EpisodeEvaluator.calc_energy_costs(
            sampling_time=self.sampling_time,
            p_chp=(s["HNHT_CHP1System_P_el"] + s["HNHT_CHP2System_P_el"]),
            p_hnht=s["hnht_electricity_consumption"],
            p_eta_without_hnht=s["eta_without_hnht_electric_power"],
            c_el_price=s["price_electricity_00h"],
            c_feed_in_tariff=s["feed_in_tariff"],
            c_self_consumption_remuneration=s["chp_remuneration_self_consumption"],
        )

    def _calc_gas_costs(self) -> None:
        s = self.state
        s["gas_costs"] = s["price_gas_00h"] * s["hnht_gas_consumption"] * self.sampling_time / SECONDS_PER_HOUR

    def _calc_maintenance_costs(self) -> None:
        s, rs = self.state, self.reward_settings
        s["maintenance_costs"] = (
            rs["chp1_maintenance_costs"] * s["HNHT_CHP1System_CHP_bStatusOn"] * self.sampling_time / SECONDS_PER_HOUR
        ) + (rs["chp2_maintenance_costs"] * s["HNHT_CHP2System_CHP_bStatusOn"] * self.sampling_time / SECONDS_PER_HOUR)

    def _calc_temperature_costs(self) -> None:
        # absolute_temperature_error is positive
        self.state["temperature_costs"] = (
            self.reward_settings["temperature_costs"] * self.state["absolute_temperature_error"]
        )

    def _calc_switching_costs(self) -> None:
        if self.n_steps == 0:
            self.state["switching_costs"] = 0.0
            return

        s, ps, rs = self.state, self.previous_state, self.reward_settings
        sc = self._switch_cost

        self.state["switching_costs"] = (
            sc(ps["HNHT_CHP1System_CHP_bStatusOn"], s["HNHT_CHP1System_CHP_bStatusOn"], rs["chp1_switching_costs"])
            + sc(ps["HNHT_CHP2System_CHP_bStatusOn"], s["HNHT_CHP2System_CHP_bStatusOn"], rs["chp2_switching_costs"])
            + sc(
                ps["HNHT_CondensingBoilerSystem_controlState_bStatusOn"],
                s["HNHT_CondensingBoilerSystem_controlState_bStatusOn"],
                rs["CondensingBoiler_switching_costs"],
            )
            + sc(
                ps["HNHT_VSIStorageSystem_controlState_bStatusOn"],
                s["HNHT_VSIStorageSystem_controlState_bStatusOn"],
                rs["vsi_storage_switching_costs"],
            )
            + sc(
                ps["HNHT_VSIStorageSystem_localState_bLoading"],
                s["HNHT_VSIStorageSystem_localState_bLoading"],
                rs["vsi_storage_switching_costs"],
            )
        )

    def _calc_termination_costs(self) -> None:
        self.state["termination_costs"] = (
            self.reward_settings["termination_costs"]
            if not self.state["Strategy_localState_bAlgorithmPermission_HNHT"]
            else 0.0
        )

    def calc_reward(self) -> float:
        if not self.check_state_variables():
            return 0.0

        self._calc_electricity_costs()
        self._calc_gas_costs()
        self._calc_maintenance_costs()
        self._calc_temperature_costs()
        self._calc_switching_costs()
        self._calc_termination_costs()

        self.state["reward_total"] = (
            self.state["electricity_costs"]
            + self.state["remuneration_feed_in"]
            + self.state["remuneration_self_consumption"]
            + self.state["gas_costs"]
            + self.state["maintenance_costs"]
            + self.state["temperature_costs"]
            + self.state["switching_costs"]
            + self.state["termination_costs"]
        )

        return float(-self.state["reward_total"])
