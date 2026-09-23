from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.dynamic_object import DynamicObject
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.consumer import (
    _heat_flow_from_observation,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.trader import TraderAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.pricing_models import (
    cool_producer_pricing,
    heat_producer_pricing,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.quantity_models import (
    cooling_utility,
    heating_utility,
)


class ConverterAgent(TraderAgent):
    def setup_agent(self) -> None:
        super().setup_agent()
        self._electricity_price_forecast: DynamicObject | None = None
        self._fuel_price_forecast: DynamicObject | None = None
        self._feed_in_tariff_forecast: DynamicObject | None = None
        exp = self.experiment_config
        self._constant_prices: dict[str, float] | None = None
        price_regime = str(exp.get("price_regime", "scenario"))
        if self._configure_constant_prices(price_regime):
            return
        if price_regime != "scenario":
            raise ValueError("price_regime must be 'scenario' or 'constant'")
        self._setup_scenario_price_sources(exp)

    def _configure_constant_prices(self, price_regime: str) -> bool:
        if price_regime != "constant":
            return False
        prices = self.experiment_config.get("constant_prices")
        required = {
            "electricity_eur_per_kwh",
            "fuel_eur_per_kwh",
            "feed_in_eur_per_kwh",
            "self_consumption_eur_per_kwh",
        }
        if not isinstance(prices, dict) or required.difference(prices):
            raise ValueError(f"constant price regime requires {sorted(required)}")
        self._constant_prices = {key: float(prices[key]) for key in required}
        return True

    def _setup_scenario_price_sources(self, exp: dict[str, Any]) -> None:
        if "cost_electricity_csv" in exp:
            csv_path = exp["cost_electricity_csv"]
        elif "cost_fuel_csv" in exp:
            csv_path = exp["cost_fuel_csv"]
        else:
            return
        path = Path(csv_path)
        if not path.is_absolute():
            if "scenario_data_dir" in exp:
                path = Path(exp["scenario_data_dir"]) / csv_path
            elif "MBC_SCENARIO_DATA_DIR" in os.environ:
                path = Path(os.environ["MBC_SCENARIO_DATA_DIR"]) / csv_path
        if not path.exists():
            return
        elec_signal = exp["electricity_price_signal"]
        fuel_signal = exp["fuel_price_signal"]
        feed_in_signal = exp["feed_in_tariff_signal"]
        try:
            self._electricity_price_forecast = DynamicObject(
                filename=str(path), sheet_name="electricity_price", signal_name=elec_signal
            )
        except Exception:
            self._electricity_price_forecast = None
        try:
            self._fuel_price_forecast = DynamicObject(
                filename=str(path), sheet_name="fuel_price", signal_name=fuel_signal
            )
        except Exception:
            self._fuel_price_forecast = None
        try:
            self._feed_in_tariff_forecast = DynamicObject(
                filename=str(path), sheet_name="feed_in_tariff", signal_name=feed_in_signal
            )
        except Exception:
            self._feed_in_tariff_forecast = None

    def get_state(self, observation: dict[str, float], control_step: int) -> None:
        super().get_state(observation, control_step)
        env_inputs = self.agent_config["base_config"]["env_inputs"]
        last_observation = self.observations[-1 - control_step]
        current_observation = self.observations[-1]
        energy_key = env_inputs["fHeatEnergy"]
        energy_difference = _heat_flow_from_observation(
            current_observation, energy_key, self.experiment_config
        ) - _heat_flow_from_observation(last_observation, energy_key, self.experiment_config)
        direction = self.agent_config["model_config"]["model_parameters"].get(
            "physical_heat_flow_direction", "injection_positive"
        )
        if direction == "withdrawal_positive":
            energy_difference *= -1
        elif direction != "injection_positive":
            raise ValueError(f"Unknown physical_heat_flow_direction: {direction!r}")
        if energy_difference < 0:
            self.trading_table[0]["real_energy_neg"] = abs(energy_difference)
        else:
            self.trading_table[0]["real_energy_pos"] = abs(energy_difference)

    def trade(self, product: dict[str, int]) -> list[dict[str, Any]]:
        physical = self._build_physical_parameters(product)
        physical["model_inputs"]["product_allocation"] = self.product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        capacity_model = self.agent_config["model_config"]["capacity_model"]
        if capacity_model == "cooling_utility":
            quantities = cooling_utility(physical)
            pricing = self._build_pricing_parameters(product, quantities)
            return cool_producer_pricing(pricing)
        if capacity_model != "heating_utility":
            raise ValueError(f"Unsupported converter capacity model: {capacity_model!r}")
        quantities = heating_utility(physical)
        pricing = self._build_pricing_parameters(product, quantities)
        pricing["model_inputs"]["is_running"] = (
            self.trading_table_longtime[-1]["cleared_energy_pos"] != 0 if self.trading_table_longtime else False
        )
        obs = self.observations[-1]
        scenario_time = obs["scenario_time"]
        start_time = scenario_time + product["lead_time"]
        end_time = start_time + product["product_type"]
        self._set_price_inputs(pricing, obs, start_time, end_time)
        return heat_producer_pricing(pricing)

    def _set_price_inputs(
        self,
        pricing: dict[str, Any],
        observation: dict[str, float],
        start_time: float,
        end_time: float,
    ) -> None:
        inputs = pricing["model_inputs"]
        inputs["electricity_price"] = self._electricity_price(observation, start_time, end_time)
        inputs["fuel_price"] = self._fuel_price(observation, start_time, end_time)
        electricity_demand_signal = self.experiment_config.get(
            "electricity_demand_signal", "eta_without_hnht_electric_power"
        )
        inputs["electricity_demand"] = observation[electricity_demand_signal]
        inputs["chp_renumeration"] = self._feed_in_price(observation, start_time, end_time)

    def _electricity_price(self, observation: dict[str, float], start_time: float, end_time: float) -> float:
        if self._constant_prices is not None:
            return self._constant_prices["electricity_eur_per_kwh"]
        if self._electricity_price_forecast is not None:
            df = self._electricity_price_forecast.get_values(start_time=start_time, end_time=end_time)
            if df.empty or "value" not in df.columns:
                raise ValueError(f"Electricity price forecast has no values for start={start_time} end={end_time}")
            return float(df["value"].mean())
        return observation["price_electricity_00h"]

    def _fuel_price(self, observation: dict[str, float], start_time: float, end_time: float) -> float:
        if self._constant_prices is not None:
            return self._constant_prices["fuel_eur_per_kwh"]
        if self._fuel_price_forecast is not None:
            df = self._fuel_price_forecast.get_values(start_time=start_time, end_time=end_time)
            if df.empty or "value" not in df.columns:
                raise ValueError(f"Fuel price forecast has no values for start={start_time} end={end_time}")
            return float(df["value"].mean())
        return observation["price_gas_00h"]

    def _feed_in_price(self, observation: dict[str, float], start_time: float, end_time: float) -> float:
        if self._constant_prices is not None:
            return self._constant_prices["feed_in_eur_per_kwh"]
        if self._feed_in_tariff_forecast is not None:
            df = self._feed_in_tariff_forecast.get_values(start_time=start_time, end_time=end_time)
            if df.empty or "value" not in df.columns:
                raise ValueError(f"Feed-in tariff forecast has no values for start={start_time} end={end_time}")
            return float(df["value"].mean())
        if "feed_in_tariff" in observation:
            return observation["feed_in_tariff"]
        if "chp_remuneration_self_consumption" in observation:
            return observation["chp_remuneration_self_consumption"]
        if "chp_remuneration_constant" in self.experiment_config:
            return float(self.experiment_config["chp_remuneration_constant"])
        raise KeyError(
            "No CHP / feed-in remuneration: add feed_in_tariff or chp_remuneration_self_consumption "
            "to the observation, or chp_remuneration_constant to experiment_config, or enable "
            "feed-in tariff forecast data"
        )
