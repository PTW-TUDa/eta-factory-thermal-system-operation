from __future__ import annotations

from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.utils.mbc_utils.components.trader import TraderAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.models.pricing_models import (
    heat_exchanger_pricing,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.models.quantity_models import (
    heat_exchanger,
)


class HeatExchangerAgent(TraderAgent):
    """Market-coupled heat exchanger using Borst's asymmetric use-case semantics."""

    def _update_physical_energy(self) -> None:
        self._get_required_observation(self.observations[-1], "fHeatFlowRate")
        transferred_energy = self._integrate_power("fHeatFlowRate", magnitude=True)
        # These are independent market sides, not two buckets of one net measurement.
        self.trading_table[0]["real_energy_pos"] = transferred_energy
        self.trading_table[0]["real_energy_neg"] = transferred_energy

    def trade(self, product: dict[str, int]) -> list[dict[str, Any]]:
        physical = self._build_physical_parameters(product)
        physical["model_inputs"]["product_allocation"] = self.product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        quantities = heat_exchanger(physical)
        pricing = self._build_pricing_parameters(product, quantities)
        return heat_exchanger_pricing(pricing)

    def _billing(self, msg: dict[str, Any]) -> None:
        """Account for hot-side withdrawal and cold-side injection independently."""

        if not self.trading_table_longtime:
            return
        hot_market, cold_market = self.agent_config["base_config"]["connections_markets"]
        market = msg["system_id"]
        if market not in {hot_market, cold_market}:
            raise ValueError(f"Heat exchanger received balancing for unconnected market {market!r}.")

        log = self.trading_table_longtime[-1]
        cleared_energy = float(sum(log[f"{product}_{market}"] for product in self.products))
        if market == hot_market:
            energy_difference = log["real_energy_neg"] - cleared_energy
        else:
            energy_difference = cleared_energy - log["real_energy_pos"]
        if np.isclose(energy_difference, 0.0, atol=1e-12):
            energy_difference = 0.0

        balancing_price = msg["price_pos"] if energy_difference >= 0 else msg["price_neg"]
        suffix = "_" + market
        log["cost_balancing_energy" + suffix] = balancing_price if energy_difference != 0 else 0.0
        log["balancing_energy" + suffix] = energy_difference

    def set_actions(self) -> dict[str, float]:
        parameters = self.agent_config["model_config"]["model_parameters"]
        hot_market, cold_market = self.agent_config["base_config"]["connections_markets"]
        if parameters["heating_use_case"] and not parameters["additional_producer"]:
            cleared_energy = self.cleared_energy_for_market(cold_market)
        elif not parameters["heating_use_case"] and not parameters["additional_producer"]:
            cleared_energy = self.cleared_energy_for_market(hot_market)
        else:
            cleared_energy = min(
                self.cleared_energy_for_market(hot_market),
                self.cleared_energy_for_market(cold_market),
            )
        outputs = self.agent_config["base_config"]["env_outputs"]
        is_on = cleared_energy > 0
        requested_power = cleared_energy * 3600 / self.trading_time if is_on else 0.0
        return {
            outputs["bSetStatusOn"]: float(is_on),
            outputs["fSetPoint"]: requested_power,
        }
