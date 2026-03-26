from __future__ import annotations

from typing import Any

from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.base.messages import balancing_energy_msg
from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.components.trader import TraderAgent
from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.models.pricing_models import (
    thermal_network_pricing,
)
from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.models.quantity_models import (
    thermal_network,
)


class SystemOperatorAgent(TraderAgent):
    def set_actions(self) -> dict[str, float]:
        return {}

    def get_state(self, observation: dict[str, float], control_step: int) -> None:
        super().get_state(observation, control_step)
        env_inputs = self.agent_config["base_config"]["env_inputs"]
        upper = observation.get(env_inputs["fUpperTemperature"], 333.15)
        lower = observation.get(env_inputs["fLowerTemperature"], 323.15)
        last = self.observations[-1 - control_step] if len(self.observations) > control_step else observation
        last_upper = last.get(env_inputs["fUpperTemperature"], upper)
        last_lower = last.get(env_inputs["fLowerTemperature"], lower)
        energy_diff = (
            self.agent_config["model_config"]["model_parameters"]["heat_capacity"]
            / 3600
            * (((upper + lower) / 2) - ((last_upper + last_lower) / 2))
        )
        if energy_diff > 0:
            self.trading_table[0]["real_energy_neg"] = abs(energy_diff)
        else:
            self.trading_table[0]["real_energy_pos"] = abs(energy_diff)

    def return_balancing_energy_price(self) -> list[dict[str, Any]]:
        log = self.trading_table[0]
        market_name = self.agent_config["base_config"]["connections_markets"][0]
        return [
            balancing_energy_msg(
                sender_id=self.name,
                reciever_id=trader,
                system_id=market_name,
                price_pos=max(0, log["price_neg"]) + self.experiment_config["positive_market_limit"],
                price_neg=max(0, log["price_pos"]) + self.experiment_config["positive_market_limit"],
            )
            for trader in self.agent_config["base_config"]["connections_traders"]
        ]

    def trade(self, product: dict[str, int]) -> list[dict[str, Any]]:
        physical = self._build_physical_parameters(product)
        physical["model_inputs"]["buy_product_allocation"] = self.buy_product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        physical["model_inputs"]["sell_product_allocation"] = self.sell_product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        quantities = thermal_network(physical)
        pricing = self._build_pricing_parameters(product, quantities)
        return thermal_network_pricing(pricing)
