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
    heat_producer_pricing,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.quantity_models import (
    heating_utility,
)


class ConverterAgent(TraderAgent):
    def setup_agent(self) -> None:
        super().setup_agent()
        self._electricity_price_forecast: DynamicObject | None = None
        self._fuel_price_forecast: DynamicObject | None = None
        self._feed_in_tariff_forecast: DynamicObject | None = None
        exp = self.experiment_config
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
        if energy_difference < 0:
            self.trading_table[0]["real_energy_neg"] = abs(energy_difference)
        else:
            self.trading_table[0]["real_energy_pos"] = abs(energy_difference)

    def trade(self, product: dict[str, int]) -> list[dict[str, Any]]:
        physical = self._build_physical_parameters(product)
        physical["model_inputs"]["product_allocation"] = self.product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        quantities = heating_utility(physical)
        pricing = self._build_pricing_parameters(product, quantities)
        pricing["model_inputs"]["is_running"] = (
            self.trading_table_longtime[-1]["cleared_energy_pos"] != 0 if self.trading_table_longtime else False
        )
        obs = self.observations[-1]
        scenario_time = obs["scenario_time"]
        start_time = scenario_time + product["lead_time"]
        end_time = start_time + product["product_type"]
        if getattr(self, "_electricity_price_forecast", None) is not None:
            df = self._electricity_price_forecast.get_values(start_time=start_time, end_time=end_time)
            if df.empty or "value" not in df.columns:
                raise ValueError(f"Electricity price forecast has no values for start={start_time} end={end_time}")
            pricing["model_inputs"]["electricity_price"] = float(df["value"].mean())
        else:
            pricing["model_inputs"]["electricity_price"] = obs["price_electricity_00h"]
        if getattr(self, "_fuel_price_forecast", None) is not None:
            df = self._fuel_price_forecast.get_values(start_time=start_time, end_time=end_time)
            if df.empty or "value" not in df.columns:
                raise ValueError(f"Fuel price forecast has no values for start={start_time} end={end_time}")
            pricing["model_inputs"]["fuel_price"] = float(df["value"].mean())
        else:
            pricing["model_inputs"]["fuel_price"] = obs["price_gas_00h"]
        pricing["model_inputs"]["electricity_demand"] = obs["eta_without_hnht_electric_power"]
        if getattr(self, "_feed_in_tariff_forecast", None) is not None:
            df = self._feed_in_tariff_forecast.get_values(start_time=start_time, end_time=end_time)
            if df.empty or "value" not in df.columns:
                raise ValueError(f"Feed-in tariff forecast has no values for start={start_time} end={end_time}")
            pricing["model_inputs"]["chp_renumeration"] = float(df["value"].mean())
        elif "feed_in_tariff" in obs:
            pricing["model_inputs"]["chp_renumeration"] = obs["feed_in_tariff"]
        elif "chp_remuneration_self_consumption" in obs:
            pricing["model_inputs"]["chp_renumeration"] = obs["chp_remuneration_self_consumption"]
        elif "chp_remuneration_constant" in self.experiment_config:
            pricing["model_inputs"]["chp_renumeration"] = self.experiment_config["chp_remuneration_constant"]
        else:
            raise KeyError(
                "No CHP / feed-in remuneration: add feed_in_tariff or chp_remuneration_self_consumption "
                "to the observation, or chp_remuneration_constant to experiment_config, or enable "
                "feed-in tariff forecast data"
            )
        return heat_producer_pricing(pricing)
