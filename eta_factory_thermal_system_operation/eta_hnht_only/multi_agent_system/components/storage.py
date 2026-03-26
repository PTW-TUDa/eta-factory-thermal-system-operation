from __future__ import annotations

from typing import Any

from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.components.trader import TraderAgent
from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.models.pricing_models import storage_pricing
from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.models.quantity_models import (
    storage as storage_quantity_model,
)


class StorageAgent(TraderAgent):
    def setup_agent(self) -> None:
        super().setup_agent()
        self.energy_costs = 0.0

    def process_msg(self, msg: dict[str, Any]) -> None:
        super().process_msg(msg)
        if msg["type"] == "balancing_energy_msg" and self.trading_table_longtime:
            log = self.trading_table_longtime[-1]
            cost = log["cleared_energy_neg"] * log["price_neg"] - log["cleared_energy_pos"] * log["price_pos"]
            self.energy_costs += cost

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

    def set_actions(self) -> dict[str, float]:
        outputs = self.agent_config["base_config"]["env_outputs"]
        if not outputs:
            return {}
        params = self.agent_config["model_config"]["model_parameters"]
        cleared_pos = self.trading_table[0]["cleared_energy_pos"]
        cleared_neg = self.trading_table[0]["cleared_energy_neg"]
        cleared = cleared_pos - cleared_neg

        if params.get("orientation_storage_mode", False):
            real_energy = self.trading_table[0]["real_energy_pos"] - self.trading_table[0]["real_energy_neg"]
            energy_difference = 0.01 if abs(real_energy) > abs(cleared) else cleared - real_energy
            b_set_status_on = 1.0 if (energy_difference != 0 and cleared != 0) else 0.0
        else:
            b_set_status_on = 1.0 if (cleared_pos != 0 or cleared_neg != 0) else 0.0

        action = {outputs["bSetStatusOn"]: b_set_status_on}
        if params["is_heat_storage"]:
            action[outputs["bLoading"]] = 0.0 if cleared >= 0 else 1.0
        else:
            action[outputs["bLoading"]] = 1.0 if cleared >= 0 else 0.0
        return action

    def trade(self, product: dict[str, int]) -> list[dict[str, Any]]:
        physical = self._build_physical_parameters(product)
        physical["model_inputs"]["buy_product_allocation"] = self.buy_product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        physical["model_inputs"]["sell_product_allocation"] = self.sell_product_allocation[product["product_type"]][
            product["lead_time"]
        ]
        quantities = storage_quantity_model(physical)
        pricing = self._build_pricing_parameters(product, quantities)
        pricing["model_inputs"]["energy_costs"] = self.energy_costs
        return storage_pricing(pricing)
