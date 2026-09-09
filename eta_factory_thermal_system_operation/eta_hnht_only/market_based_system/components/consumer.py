from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.dynamic_object import DynamicObject
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.trader import TraderAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting import (
    LEGACY_SCENARIO_WINDOW_PROVIDER,
    DemandForecastProvider,
    DemandForecastRequest,
    DemandSignConvention,
    ForecastUnavailableError,
    build_demand_forecast_provider,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.pricing_models import demand_pricing
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.quantity_models import (
    demand_prescribed,
)

# Agents JSON may use scenario-style cumulative keys; WMZ sensors (plant or FMU) publish under these names.
HEAT_FLOW_SCENARIO_KEY_TO_WMZ = {
    "fHeatEnergy_StaticHeating": "HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate",
    "fHeatEnergy_CentralMachineHeating": "HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate",
    "fHeatEnergy_HeatExchanger1": "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate",
}

# Simulation FMU / observation vector may name the same quantity differently than live GLT paths.
SIM_HEAT_FLOW_ALIASES: dict[str, str] = {}


def _mbc_observation_mode(experiment_config: dict[str, Any]) -> str:
    if "mbc_observation_mode" in experiment_config:
        mode = str(experiment_config["mbc_observation_mode"]).strip().lower()
        if mode in ("live", "sim"):
            return mode
        raise ValueError(f"mbc_observation_mode must be 'live' or 'sim', not {mode!r}")
    if os.environ.get("MBC_EXPECT_MODE", "").strip().lower() == "live":
        return "live"
    return "sim"


def _heat_flow_from_observation(
    observation: dict[str, float],
    energy_key: str,
    experiment_config: dict[str, Any],
) -> float:
    mode = _mbc_observation_mode(experiment_config)
    if energy_key in observation:
        return observation[energy_key]
    if mode == "live":
        if energy_key in HEAT_FLOW_SCENARIO_KEY_TO_WMZ:
            alt = HEAT_FLOW_SCENARIO_KEY_TO_WMZ[energy_key]
            if alt in observation:
                return observation[alt]
    elif mode == "sim":
        if energy_key in SIM_HEAT_FLOW_ALIASES:
            alt = SIM_HEAT_FLOW_ALIASES[energy_key]
            if alt in observation:
                return observation[alt]
        if energy_key in HEAT_FLOW_SCENARIO_KEY_TO_WMZ:
            alt = HEAT_FLOW_SCENARIO_KEY_TO_WMZ[energy_key]
            if alt in observation:
                return observation[alt]
    detail = ""
    if energy_key in HEAT_FLOW_SCENARIO_KEY_TO_WMZ:
        detail = f" (or WMZ alias {HEAT_FLOW_SCENARIO_KEY_TO_WMZ[energy_key]!r})"
    elif mode == "sim" and energy_key in SIM_HEAT_FLOW_ALIASES:
        detail = f" (or sim alias {SIM_HEAT_FLOW_ALIASES[energy_key]!r})"
    raise KeyError(f"Observation missing heat flow for {energy_key!r} in {mode!r} mode{detail}")


class ConsumerAgent(TraderAgent):
    def setup_agent(self) -> None:
        super().setup_agent()
        self.min_demand = 0.0
        self.has_demand = False
        self.demands: DynamicObject | None = None
        self.demand_forecast_provider: DemandForecastProvider | None = None
        model_parameters = self.agent_config["model_config"]["model_parameters"]
        self.demand_signal = str(model_parameters.get("demand_signal", self.name))
        self.demand_forecast_provider_id = str(
            model_parameters.get("forecast_provider", LEGACY_SCENARIO_WINDOW_PROVIDER)
        )
        self.forecast_sign_convention = DemandSignConvention(
            model_parameters.get("forecast_sign_convention", DemandSignConvention.POSITIVE_FOR_CONSUMPTION)
        )
        self.short_product_forecast_mode = str(model_parameters["short_product_forecast_mode"])
        self.short_product_forecast_margin = float(model_parameters["short_product_forecast_margin"])
        self.short_product_forecast_std_factor = float(model_parameters["short_product_forecast_std_factor"])
        self.short_product_volatility_threshold = float(model_parameters["short_product_volatility_threshold"])
        self.forecast_source_cadence_s = model_parameters.get("forecast_source_cadence_s", 60)
        if model_parameters.get("demand"):
            demand_file = model_parameters["demand"]
            try:
                path = Path(demand_file)
                if not path.is_absolute():
                    if "scenario_data_dir" in self.experiment_config:
                        base = self.experiment_config["scenario_data_dir"]
                    elif "MBC_SCENARIO_DATA_DIR" in os.environ:
                        base = os.environ["MBC_SCENARIO_DATA_DIR"]
                    else:
                        raise KeyError(
                            "Relative demand path requires scenario_data_dir in experiment_config "
                            "or MBC_SCENARIO_DATA_DIR in the environment"
                        )
                    path = Path(base) / demand_file
                demand_path = str(path)
                self.demands = DynamicObject(
                    filename=demand_path,
                    sheet_name=self.name,
                    signal_name=self.demand_signal,
                )
                self.has_demand = True
            except BaseException:
                self.has_demand = False
            if self.demands is not None:
                self.demand_forecast_provider = build_demand_forecast_provider(
                    self.demand_forecast_provider_id,
                    demand_source=self.demands,
                    short_product_s=self.shorttime_product,
                    short_product_aggregator=self._aggregate_short_product_demand,
                    source_cadence_s=self.forecast_source_cadence_s,
                    sign_convention=self.forecast_sign_convention,
                )

    @staticmethod
    def _forecast_to_market_demand(point_kw: float, sign_convention: DemandSignConvention) -> float:
        if sign_convention is DemandSignConvention.NEGATIVE_FOR_CONSUMPTION:
            return -point_kw
        return point_kw

    def _aggregate_short_product_demand(self, values: np.ndarray) -> float:
        mode = self.short_product_forecast_mode
        mean_val = float(np.mean(values))
        p95_val = float(np.quantile(values, 0.95))
        if mode == "max_mean_p95":
            return max(mean_val, p95_val) * (1.0 + self.short_product_forecast_margin)

        direction = -1.0 if mean_val < 0 else 1.0
        values_abs = np.abs(values)
        mean_abs = float(np.mean(values_abs))
        std_abs = float(np.std(values_abs))
        margin = 1.0 + self.short_product_forecast_margin

        if mode == "max_mean_p99":
            p99_abs = float(np.quantile(values_abs, 0.99))
            return direction * max(mean_abs, p99_abs) * margin
        if mode == "max_only":
            max_abs = float(np.max(values_abs))
            return direction * max_abs * margin
        if mode == "mean_plus_std":
            uplift_abs = mean_abs + self.short_product_forecast_std_factor * std_abs
            return direction * uplift_abs * margin
        if mode == "adaptive_quantile":
            volatility = std_abs / mean_abs if mean_abs > 0 else 0.0
            quantile = 0.99 if volatility >= self.short_product_volatility_threshold else 0.95
            q_abs = float(np.quantile(values_abs, quantile))
            return direction * max(mean_abs, q_abs) * margin
        return mean_val

    def get_state(self, observation: dict[str, float], control_step: int) -> None:
        super().get_state(observation, control_step)
        env_inputs = self.agent_config["base_config"]["env_inputs"]
        energy_key = env_inputs["fHeatEnergy"]
        last_observation = self.observations[-1 - control_step]
        current_val = _heat_flow_from_observation(observation, energy_key, self.experiment_config)
        last_val = _heat_flow_from_observation(last_observation, energy_key, self.experiment_config)
        energy_difference = current_val - last_val
        if energy_difference > 0:
            self.trading_table[0]["real_energy_neg"] = abs(energy_difference)
        else:
            self.trading_table[0]["real_energy_pos"] = abs(energy_difference)

    def set_actions(self) -> dict[str, float]:
        action = super().set_actions()
        if not action:
            return {}
        cleared = self.trading_table[0]["cleared_energy_pos"] - self.trading_table[0]["cleared_energy_neg"]
        if abs(self.min_demand) > abs(cleared):
            cleared = -self.min_demand
            outputs = self.agent_config["base_config"]["env_outputs"]
            if self.experiment_config["is_power_controlled"]:
                action[outputs["bSetStatusOn"]] = 1.0 if cleared != 0 else 0.0
                action[outputs["fSetPoint"]] = abs(cleared) * 3600 / self.trading_time
            else:
                real = self.trading_table[0]["real_energy_pos"] - self.trading_table[0]["real_energy_neg"]
                energy_diff = cleared - real
                time_left = (
                    (self.trading_time / self.experiment_config["sampling_time"]) - self.control_step
                ) * self.experiment_config["sampling_time"]
                action[outputs["bSetStatusOn"]] = 1.0 if energy_diff != 0 and cleared != 0 else 0.0
                action[outputs["fSetPoint"]] = (abs(energy_diff) * 3600) / time_left
        return action

    def trade(self, product: dict[str, int]) -> list[dict[str, Any]]:
        physical = self._build_physical_parameters(product)
        physical["model_inputs"]["product_allocation"] = self.product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        demand_power = (
            (self.trading_table[0]["real_energy_neg"] - self.trading_table[0]["real_energy_pos"])
            * 3600
            / self.trading_time
        )
        if self.has_demand and self.demand_forecast_provider is not None:
            request = DemandForecastRequest(
                agent_id=self.name,
                signal_id=self.demand_signal,
                issued_at_s=self.scenario_time,
                product_duration_s=product["product_type"],
                lead_time_s=product["lead_time"],
            )
            try:
                forecast = self.demand_forecast_provider.predict(request)
                demand_power = self._forecast_to_market_demand(
                    forecast.point_kw,
                    forecast.sign_convention,
                )
            except ForecastUnavailableError:
                pass
        physical["model_inputs"]["demand"] = demand_power
        quantities = demand_prescribed(physical)
        if physical["model_inputs"]["shorttime_product"]:
            self.min_demand = float(quantities["thermal_energy_min"][0])
        pricing = self._build_pricing_parameters(product, quantities)
        return demand_pricing(pricing)
