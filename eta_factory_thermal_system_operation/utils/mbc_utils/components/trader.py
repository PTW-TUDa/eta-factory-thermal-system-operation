from __future__ import annotations

from itertools import pairwise
from math import fsum, isfinite
from typing import Any

from ..base.base_agent import BaseAgent


class TraderAgent(BaseAgent):
    def setup_agent(self) -> None:
        var_names = [
            "cleared_energy_pos",
            "cleared_energy_neg",
            "real_energy_pos",
            "real_energy_neg",
            "price_pos",
            "price_neg",
        ]
        for market in self.agent_config["base_config"]["connections_markets"]:
            for product in self.products:
                var_names.append(f"{product}_{market}")
                var_names.append(f"price_{product}_{market}")
        longest_product = max(self.products.keys())
        longest_lead = max(self.products[longest_product])
        horizon = int((longest_product + longest_lead) / self.trading_time)
        self.trading_table = [dict.fromkeys(var_names, 0.0) for _ in range(horizon)]
        self.shorttime_product = min(self.products.keys())
        self.observations: list[dict[str, float]] = []
        self._physical_interval_start = 0
        if self.type in {"system_operator", "storage"}:
            self.buy_product_allocation: dict[int, dict[int, float]] = {}
            self.sell_product_allocation: dict[int, dict[int, float]] = {}
            buy_allocs = self.agent_config["model_config"]["model_parameters"]["buy_product_allocation"]
            sell_allocs = self.agent_config["model_config"]["model_parameters"]["sell_product_allocation"]
            for product, lead_times, allocations in zip(
                self.products.keys(), self.products.values(), buy_allocs, strict=False
            ):
                self.buy_product_allocation[product] = dict(zip(lead_times, allocations, strict=False))
            for product, lead_times, allocations in zip(
                self.products.keys(), self.products.values(), sell_allocs, strict=False
            ):
                self.sell_product_allocation[product] = dict(zip(lead_times, allocations, strict=False))
        else:
            self.product_allocation: dict[int, dict[int, float]] = {}
            allocs = self.agent_config["model_config"]["model_parameters"]["product_allocation"]
            for product, lead_times, allocations in zip(
                self.products.keys(), self.products.values(), allocs, strict=False
            ):
                self.product_allocation[product] = dict(zip(lead_times, allocations, strict=False))

    def _get_required_observation(self, observation: dict[str, float], input_name: str) -> float:
        return observation[self._observation_key(observation, input_name)]

    def _observation_key(self, observation: dict[str, float], input_name: str) -> str:
        base_config = self.agent_config["base_config"]
        primary_key = base_config["env_inputs"][input_name]
        aliases = base_config.get("observation_aliases", {}).get(input_name, [])
        observation_keys = (primary_key, *aliases)
        for observation_key in observation_keys:
            if observation_key in observation:
                return observation_key
        raise KeyError(
            f"Observation missing required input {input_name!r}; configured observation keys: {observation_keys!r}"
        )

    def process_msg(self, msg: dict[str, Any]) -> None:
        if msg["type"] == "trade_msg":
            self._process_clearing(msg)
        elif msg["type"] == "balancing_energy_msg":
            self._billing(msg)

    def _billing(self, msg: dict[str, Any]) -> None:
        if not self.trading_table_longtime:
            return
        log = self.trading_table_longtime[-1]
        energy_difference = (log["cleared_energy_pos"] - log["cleared_energy_neg"]) - (
            log["real_energy_pos"] - log["real_energy_neg"]
        )
        if energy_difference >= 0:
            balancing_cost = energy_difference * msg["price_pos"]
        else:
            balancing_cost = energy_difference * msg["price_neg"]
        suffix = "_" + msg["system_id"]
        log["cost_balancing_energy" + suffix] = balancing_cost / energy_difference if energy_difference != 0 else 0.0
        log["balancing_energy" + suffix] = energy_difference

    def _process_clearing(self, msg: dict[str, Any]) -> None:
        trade_suffix = "_neg" if msg["trade_type"] == "buy" else "_pos"
        min_horizon = int(msg["product_lead_time"] / self.trading_time)
        max_horizon = int((msg["product_lead_time"] + msg["product_type"]) / self.trading_time)
        quantity = msg["quantity"] / (max_horizon - min_horizon)
        for idx in range(min_horizon, max_horizon):
            market_quantity_key = f"{msg['product_type']}_{msg['sender_id']}"
            market_price_key = f"price_{msg['product_type']}_{msg['sender_id']}"
            current_market_quantity = self.trading_table[idx][market_quantity_key]
            if self.trading_table[idx]["cleared_energy" + trade_suffix] != 0:
                current = self.trading_table[idx]["cleared_energy" + trade_suffix]
                self.trading_table[idx]["price" + trade_suffix] = (
                    current * self.trading_table[idx]["price" + trade_suffix] + quantity * msg["price"]
                ) / (current + quantity)
            else:
                self.trading_table[idx]["price" + trade_suffix] = msg["price"]
            if current_market_quantity != 0:
                self.trading_table[idx][market_price_key] = (
                    current_market_quantity * self.trading_table[idx][market_price_key] + quantity * msg["price"]
                ) / (current_market_quantity + quantity)
            else:
                self.trading_table[idx][market_price_key] = msg["price"]
            self.trading_table[idx]["cleared_energy" + trade_suffix] += quantity
            self.trading_table[idx][market_quantity_key] += quantity

    def cleared_energy_for_market(self, market: str, horizon: int = 0) -> float:
        """Return all product-specific energy cleared on one market and horizon."""

        return float(sum(self.trading_table[horizon][f"{product}_{market}"] for product in self.products))

    def get_state(self, observation: dict[str, float], control_step: int) -> None:
        self.observations.append(observation)
        self.experiment_time = observation["time"]
        self.scenario_time = observation["scenario_time"]
        self.control_step = control_step
        # Complete physical accounting before archiving the ending interval.
        self._update_physical_energy()
        if control_step == 0:
            log = self.trading_table[0].copy()
            log["time"] = self.experiment_time
            log["scenario_time"] = self.scenario_time
            self.trading_table_longtime.append(log)
            self.trading_table.append(dict.fromkeys(self.trading_table[0], 0.0))
            self.trading_table.pop(0)
            self._physical_interval_start = len(self.observations) - 1
            self._set_net_physical_energy(0.0)

    def _update_physical_energy(self) -> None:
        """Subclasses update the current physical ledger before settlement."""

    def _set_net_physical_energy(self, energy_kwh: float) -> None:
        self.trading_table[0]["real_energy_pos"] = max(energy_kwh, 0.0)
        self.trading_table[0]["real_energy_neg"] = max(-energy_kwh, 0.0)

    def _physical_samples(self) -> list[dict[str, float]]:
        return self.observations[self._physical_interval_start :]

    def _integrate_power(self, input_name: str, *, magnitude: bool = False) -> float:
        samples = self._physical_samples()
        energies = []
        for previous, current in pairwise(samples):
            seconds = current["time"] - previous["time"]
            power = self._get_required_observation(current, input_name)
            if seconds < 0 or not isfinite(seconds) or not isfinite(power):
                raise ValueError("Physical power integration requires finite power and monotonic time.")
            energies.append((abs(power) if magnitude else power) * seconds / 3600)
        return fsum(energies)

    def _measured_net_energy(self, default_direction: str) -> float:
        samples = self._physical_samples()
        key = self._observation_key(samples[-1], "fHeatEnergy")
        mappings = self.agent_config["base_config"].get("physical_measurements")
        # Preserve cumulative-meter callers; use-case configurations declare actual sources.
        measurement = (
            {"kind": "cumulative_energy", "unit": "kWh", "positive_direction": default_direction}
            if mappings is None
            else mappings[key]
        )
        if mappings is not None:
            for sample in samples:
                source = self._observation_key(sample, "fHeatEnergy")
                if mappings[source] != measurement:
                    raise ValueError("Physical measurement semantics changed within a settlement interval.")
        kind, unit = measurement["kind"], measurement["unit"]
        if kind == "power" and unit == "kW":
            energy = self._integrate_power("fHeatEnergy")
        elif kind == "cumulative_energy" and unit in {"kWh", "Wh", "J", "kJ"}:
            factor = {"kWh": 1.0, "Wh": 1e-3, "J": 1 / 3_600_000, "kJ": 1 / 3600}[unit]
            energy = (samples[-1][key] - samples[0][key]) * factor
        else:
            raise ValueError(f"Unsupported physical measurement: {kind!r}, {unit!r}.")
        direction = measurement["positive_direction"]
        if direction not in {"injection", "withdrawal"} or not isfinite(energy):
            raise ValueError("Physical measurement requires a valid direction and finite energy.")
        return energy if direction == "injection" else -energy

    def _build_physical_parameters(self, product: dict[str, int]) -> dict[str, Any]:
        min_horizon = int(product["lead_time"] / self.trading_time)
        max_horizon = int((product["lead_time"] + product["product_type"]) / self.trading_time)
        observation = self.observations[-1]
        inputs: dict[str, Any] = {
            key: observation[value]
            for key, value in self.agent_config["base_config"]["env_inputs"].items()
            if value in observation
        }
        inputs["cleared_energy_pos"] = [row["cleared_energy_pos"] for row in self.trading_table][
            min_horizon:max_horizon
        ]
        inputs["cleared_energy_neg"] = [row["cleared_energy_neg"] for row in self.trading_table][
            min_horizon:max_horizon
        ]
        inputs["trading_time"] = self.trading_time
        inputs["product_type"] = product["product_type"]
        inputs["shorttime_product"] = product["product_type"] == self.shorttime_product
        return {
            "model_parameters": self.agent_config["model_config"]["model_parameters"],
            "model_inputs": inputs,
        }

    def _build_pricing_parameters(self, product: dict[str, int], quantities: dict[str, Any]) -> dict[str, Any]:
        observation = self.observations[-1]
        min_horizon = int(product["lead_time"] / self.trading_time)
        max_horizon = int((product["lead_time"] + product["product_type"]) / self.trading_time)
        inputs: dict[str, Any] = {
            key: observation[value]
            for key, value in self.agent_config["base_config"]["env_inputs"].items()
            if value in observation
        }
        inputs["quantities"] = quantities
        inputs["product_type"] = product["product_type"]
        inputs["product_lead_time"] = product["lead_time"]
        inputs["positive_market_limit"] = self.experiment_config["positive_market_limit"]
        inputs["negative_market_limit"] = self.experiment_config["negative_market_limit"]
        inputs["shorttime_product"] = product["product_type"] == self.shorttime_product
        inputs["cleared_energy_pos"] = [row["cleared_energy_pos"] for row in self.trading_table][
            min_horizon:max_horizon
        ]
        inputs["cleared_energy_neg"] = [row["cleared_energy_neg"] for row in self.trading_table][
            min_horizon:max_horizon
        ]
        inputs["price_pos"] = [row["price_pos"] for row in self.trading_table][min_horizon:max_horizon]
        inputs["price_neg"] = [row["price_neg"] for row in self.trading_table][min_horizon:max_horizon]
        model_parameters = dict(self.agent_config["model_config"]["model_parameters"])
        model_parameters["markets"] = self.agent_config["base_config"]["connections_markets"]
        model_parameters["name"] = self.name
        return {"model_parameters": model_parameters, "model_inputs": inputs}

    def set_actions(self) -> dict[str, float]:
        outputs = self.agent_config["base_config"]["env_outputs"]
        if not outputs:
            return {}
        cleared = self.trading_table[0]["cleared_energy_pos"] - self.trading_table[0]["cleared_energy_neg"]
        if self.experiment_config["is_power_controlled"]:
            b_set = 1.0 if cleared != 0 else 0.0
            f_set = abs(cleared) * 3600 / self.trading_time
        else:
            real = self.trading_table[0]["real_energy_pos"] - self.trading_table[0]["real_energy_neg"]
            energy_diff = 0.01 if abs(real) > abs(cleared) else cleared - real
            time_left = (
                (self.trading_time / self.experiment_config["sampling_time"]) - self.control_step
            ) * self.experiment_config["sampling_time"]
            b_set = 1.0 if energy_diff != 0 and cleared != 0 else 0.0
            f_set = (abs(energy_diff) * 3600) / time_left
        return {outputs["bSetStatusOn"]: b_set, outputs["fSetPoint"]: f_set}

    def trade(self, product: dict[str, int]) -> list[dict[str, Any]]:
        raise NotImplementedError
