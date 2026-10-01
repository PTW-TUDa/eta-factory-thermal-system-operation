from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.utils.mbc_utils.base.dynamic_object import DynamicObject
from eta_factory_thermal_system_operation.utils.mbc_utils.components.trader import TraderAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.models.pricing_models import (
    heat_pump_pricing,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.models.quantity_models import heat_pump


class HeatPumpAgent(TraderAgent):
    """Two-market heat-pump agent adapted from Borst's coupled trading logic."""

    def setup_agent(self) -> None:
        super().setup_agent()
        self.cop = 1.0
        self._electricity_price_forecast: DynamicObject | None = None
        csv_name = self.experiment_config.get("cost_electricity_csv")
        if not csv_name:
            return
        path = Path(csv_name)
        if not path.is_absolute():
            data_dir = self.experiment_config.get("scenario_data_dir") or os.environ.get("MBC_SCENARIO_DATA_DIR")
            if data_dir:
                path = Path(data_dir) / path
        if not path.exists():
            return
        try:
            self._electricity_price_forecast = DynamicObject(
                filename=str(path),
                sheet_name="electricity_price",
                signal_name=self.experiment_config["electricity_price_signal"],
            )
        except (KeyError, OSError, ValueError):
            self._electricity_price_forecast = None

    def get_state(self, observation: dict[str, float], control_step: int) -> None:
        super().get_state(observation, control_step)
        inputs = self.agent_config["base_config"]["env_inputs"]
        heat_power = abs(observation[inputs["fHeatFlowRate"]])
        electric_power = abs(observation[inputs["fElectricPower"]])
        if heat_power > 0.01 and electric_power > 0.01:
            self.cop = heat_power / electric_power
        if control_step == 0:
            heating_energy = 0.0
        else:
            samples = self.observations[-control_step:]
            mean_power = float(np.mean([abs(sample[inputs["fHeatFlowRate"]]) for sample in samples]))
            heating_energy = mean_power * control_step * self.experiment_config["sampling_time"] / 3600
        source_energy = heating_energy * max(1.0 - 1.0 / self.cop, 0.0) if self.cop > 0 else 0.0
        self.trading_table[0]["real_energy_pos"] = heating_energy
        self.trading_table[0]["real_energy_neg"] = source_energy

    def trade(self, product: dict[str, int]) -> list[dict[str, Any]]:
        physical = self._build_physical_parameters(product)
        physical["model_inputs"]["product_allocation"] = self.product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        quantities = heat_pump(physical)
        pricing = self._build_pricing_parameters(product, quantities)
        pricing["model_inputs"]["is_running"] = bool(
            self.trading_table_longtime
            and (
                self.trading_table_longtime[-1]["cleared_energy_pos"]
                or self.trading_table_longtime[-1]["cleared_energy_neg"]
            )
        )
        pricing["model_inputs"]["electricity_price"] = self._electricity_price(product)
        return heat_pump_pricing(pricing)

    def _billing(self, msg: dict[str, Any]) -> None:
        """Evaluate balancing per thermal market from cleared and physical energy."""

        if not self.trading_table_longtime:
            return
        hot_market, cold_market = self.agent_config["base_config"]["connections_markets"]
        market = msg["system_id"]
        if market not in {hot_market, cold_market}:
            raise ValueError(f"Heat pump received balancing for unconnected market {market!r}.")

        log = self.trading_table_longtime[-1]
        cleared_energy = float(sum(log[f"{product}_{market}"] for product in self.products))
        if market == hot_market:
            energy_difference = cleared_energy - log["real_energy_pos"]
        else:
            energy_difference = log["real_energy_neg"] - cleared_energy
        if np.isclose(energy_difference, 0.0, atol=1e-12):
            energy_difference = 0.0

        balancing_price = msg["price_pos"] if energy_difference >= 0 else msg["price_neg"]
        suffix = "_" + market
        log["cost_balancing_energy" + suffix] = balancing_price if energy_difference != 0 else 0.0
        log["balancing_energy" + suffix] = energy_difference

    def set_actions(self) -> dict[str, float]:
        hot_market, cold_market = self.agent_config["base_config"]["connections_markets"]
        heating_energy = self.cleared_energy_for_market(hot_market)
        source_energy = self.cleared_energy_for_market(cold_market)
        inputs = self.agent_config["base_config"]["env_inputs"]
        observation = self.observations[-1]
        hot_temperature_k = observation[inputs["fReturnTemperature_hot"]] + 273.15
        cold_temperature_k = observation[inputs["fReturnTemperature_cold"]] + 273.15
        lift = hot_temperature_k - cold_temperature_k
        ideal_cop = hot_temperature_k / lift if lift > 0 else 1.0
        heating_from_source = source_energy * ideal_cop / (ideal_cop - 1.0) if ideal_cop > 1.0 else 0.0
        cleared_energy = min(heating_energy, heating_from_source)
        outputs = self.agent_config["base_config"]["env_outputs"]
        is_on = cleared_energy > 0
        requested_power = cleared_energy * 3600 / self.trading_time if is_on else 0.0
        return {
            outputs["bSetStatusOn"]: float(is_on),
            outputs["fSetPoint"]: requested_power,
        }

    def _electricity_price(self, product: dict[str, int]) -> float:
        observation = self.observations[-1]
        if self._electricity_price_forecast is None:
            return float(observation["price_electricity_00h"])
        start_time = self.scenario_time + product["lead_time"]
        end_time = start_time + product["product_type"]
        values = self._electricity_price_forecast.get_values(start_time=start_time, end_time=end_time)
        if values.empty or "value" not in values:
            return float(observation["price_electricity_00h"])
        return float(values["value"].mean())
