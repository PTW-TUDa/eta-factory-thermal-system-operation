from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.base.dynamic_object import DynamicObject
from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.components.trader import TraderAgent
from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.models.pricing_models import (
    heat_producer_pricing,
)
from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.models.quantity_models import heating_utility


class ConverterAgent(TraderAgent):
    def setup_agent(self) -> None:
        super().setup_agent()
        self._electricity_price_forecast: DynamicObject | None = None
        self._fuel_price_forecast: DynamicObject | None = None
        self._feed_in_tariff_forecast: DynamicObject | None = None
        csv_path = self.experiment_config.get("cost_electricity_csv") or self.experiment_config.get("cost_fuel_csv")
        if not csv_path:
            return
        base = self.experiment_config.get("scenario_data_dir") or os.environ.get("MAS_SCENARIO_DATA_DIR")
        path = Path(csv_path)
        if not path.is_absolute() and base:
            path = Path(base) / csv_path
        if not path.exists():
            return
        try:
            elec_signal = self.experiment_config.get("electricity_price_signal", "electricity_price_euro_per_kWh")
            self._electricity_price_forecast = DynamicObject(
                filename=str(path), sheet_name="electricity_price", signal_name=elec_signal
            )
        except Exception:
            self._electricity_price_forecast = None
        try:
            fuel_signal = self.experiment_config.get("fuel_price_signal", "gas_price_euro_per_kWh")
            self._fuel_price_forecast = DynamicObject(
                filename=str(path), sheet_name="fuel_price", signal_name=fuel_signal
            )
        except Exception:
            self._fuel_price_forecast = None
        try:
            feed_in_signal = self.experiment_config.get("feed_in_tariff_signal", "feed_in_tariff_euro_per_kWh")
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
        energy_difference = current_observation.get(energy_key, 0.0) - last_observation.get(energy_key, 0.0)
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
        scenario_time = obs.get("scenario_time", obs.get("time", 0.0))
        start_time = scenario_time + product["lead_time"]
        end_time = start_time + product["product_type"]
        if getattr(self, "_electricity_price_forecast", None) is not None:
            df = self._electricity_price_forecast.get_values(start_time=start_time, end_time=end_time)
            pricing["model_inputs"]["electricity_price"] = (
                float(df["value"].mean())
                if not df.empty and "value" in df.columns
                else obs.get("price_electricity_00h", 0.2)
            )
        else:
            pricing["model_inputs"]["electricity_price"] = obs.get("price_electricity_00h", 0.2)
        if getattr(self, "_fuel_price_forecast", None) is not None:
            df = self._fuel_price_forecast.get_values(start_time=start_time, end_time=end_time)
            pricing["model_inputs"]["fuel_price"] = (
                float(df["value"].mean()) if not df.empty and "value" in df.columns else obs.get("price_gas_00h", 0.08)
            )
        else:
            pricing["model_inputs"]["fuel_price"] = obs.get("price_gas_00h", 0.08)
        pricing["model_inputs"]["electricity_demand"] = obs.get("eta_without_hnht_electric_power", 0.0)
        feed_in_fallback = obs.get("feed_in_tariff", self.experiment_config.get("chp_remuneration_constant", 0.0))
        if getattr(self, "_feed_in_tariff_forecast", None) is not None:
            df = self._feed_in_tariff_forecast.get_values(start_time=start_time, end_time=end_time)
            pricing["model_inputs"]["chp_renumeration"] = (
                float(df["value"].mean()) if not df.empty and "value" in df.columns else feed_in_fallback
            )
        else:
            pricing["model_inputs"]["chp_renumeration"] = feed_in_fallback
        return heat_producer_pricing(pricing)
