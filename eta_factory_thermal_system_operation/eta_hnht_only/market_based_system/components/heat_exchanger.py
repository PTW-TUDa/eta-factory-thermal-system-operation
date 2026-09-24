from __future__ import annotations

from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.trader import TraderAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.pricing_models import (
    heat_exchanger_pricing,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.quantity_models import (
    heat_exchanger,
)


class HeatExchangerAgent(TraderAgent):
    """Market-coupled heat exchanger using Borst's asymmetric use-case semantics."""

    def get_state(self, observation: dict[str, float], control_step: int) -> None:
        super().get_state(observation, control_step)
        flow_key = self.agent_config["base_config"]["env_inputs"]["fHeatFlowRate"]
        if control_step == 0:
            transferred_energy = 0.0
        else:
            samples = self.observations[-control_step:]
            mean_power = float(np.mean([abs(sample[flow_key]) for sample in samples]))
            transferred_energy = mean_power * control_step * self.experiment_config["sampling_time"] / 3600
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
