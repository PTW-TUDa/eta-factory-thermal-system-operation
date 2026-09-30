from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

from ..base.dynamic_object import DynamicObject
from ..models.pricing_models import demand_pricing
from ..models.quantity_models import (
    demand_prescribed,
)
from .trader import TraderAgent


class ConsumerAgent(TraderAgent):
    def setup_agent(self) -> None:
        super().setup_agent()
        self.min_demand = 0.0
        self.has_demand = False
        self.demands: DynamicObject | None = None
        model_parameters = self.agent_config["model_config"]["model_parameters"]
        self.short_product_forecast_mode = str(model_parameters["short_product_forecast_mode"])
        self.short_product_forecast_margin = float(model_parameters["short_product_forecast_margin"])
        self.short_product_forecast_std_factor = float(model_parameters["short_product_forecast_std_factor"])
        self.short_product_volatility_threshold = float(model_parameters["short_product_volatility_threshold"])
        if model_parameters.get("demand"):
            demand_file = model_parameters["demand"]
            demand_signal = model_parameters["demand_signal"]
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
                self.demands = DynamicObject(filename=demand_path, sheet_name=self.name, signal_name=demand_signal)
                self.has_demand = True
            except BaseException:
                self.has_demand = False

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
        last_observation = self.observations[-1 - control_step]
        current_val = self._get_required_observation(observation, "fHeatEnergy")
        last_val = self._get_required_observation(last_observation, "fHeatEnergy")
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
            -(self.trading_table[0]["real_energy_neg"] - self.trading_table[0]["real_energy_pos"])
            * 3600
            / self.trading_time
        )
        if self.has_demand and self.demands is not None:
            start_time = self.scenario_time + product["lead_time"]
            end_time = start_time + product["product_type"]
            demand_values = self.demands.get_values(start_time=start_time, end_time=end_time)
            if not demand_values.empty and "value" in demand_values:
                values = demand_values["value"].to_numpy(dtype=float)
                if product["product_type"] == self.shorttime_product:
                    demand_power = self._aggregate_short_product_demand(values)
                else:
                    demand_power = float(np.mean(values))
        physical["model_inputs"]["demand"] = demand_power
        quantities = demand_prescribed(physical)
        if physical["model_inputs"]["shorttime_product"]:
            self.min_demand = float(quantities["thermal_energy_min"][0])
        pricing = self._build_pricing_parameters(product, quantities)
        return demand_pricing(pricing)
