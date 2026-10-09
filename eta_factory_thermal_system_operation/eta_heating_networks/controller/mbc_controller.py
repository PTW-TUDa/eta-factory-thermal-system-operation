from __future__ import annotations

import logging
from copy import copy
from typing import Any

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.environment.eta_heating_networks_sim import (
    HeatingNetworks,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.boiler_dispatch import (
    BOILER_RETURN_K,
    BOILER_VOLUME_FLOW_M3_S,
    validate_boiler_dispatch_mode,
)
from eta_factory_thermal_system_operation.eta_hnht_only.controller.mbc_controller import (
    MBCController as HNHTOnlyMBCController,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_exchanger import HeatExchangerAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_pump import HeatPumpAgent


class MBCController(HNHTOnlyMBCController):
    """Reuse the corrected EFTSO MBC loop for independent HNHT and HNLT markets."""

    def __init__(
        self,
        *args: Any,
        boiler_dispatch_mode: str = "fixed_temperature",
        boiler_diagnostics: bool = False,
        **kwargs: Any,
    ) -> None:
        validate_boiler_dispatch_mode(boiler_dispatch_mode)
        if boiler_dispatch_mode == "quantity_temperature":
            env = kwargs.get("env", args[1] if len(args) > 1 else None)
            if env is None or any(type(getattr(e, "unwrapped", e)) is not HeatingNetworks for e in env.envs):
                raise ValueError("quantity_temperature is restricted to the HeatingNetworks simulation environment")
        super().__init__(*args, **kwargs)
        self.component_action_adapter = MBCComponentActionAdapter(
            self.action_names, boiler_dispatch_mode=boiler_dispatch_mode
        )
        self.boiler_diagnostics = boiler_diagnostics or boiler_dispatch_mode == "quantity_temperature"
        self.boiler_dispatch_records: list[dict] = []
        self._latest_observation: dict[str, float] = {}

    def control_rules(self, observation: np.ndarray | dict[str, object]) -> np.ndarray:
        self._latest_observation = self._observation_to_dict(observation)
        return super().control_rules(observation)

    def _to_mbc_action_vector(self, action: dict[str, float]) -> np.ndarray:
        mapped = self.component_action_adapter.adapt(action, self._latest_observation)
        if self.boiler_diagnostics:
            slot = self.traders["CondensingBoilerSystem"].trading_table[0]
            obs = self._latest_observation
            record = {
                "time_s": self.time - self.sampling_time,
                "allocated_sell_kwh": slot["cleared_energy_pos"],
                "allocated_buy_kwh": slot["cleared_energy_neg"],
                "requested_power_kw": action["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"],
                "return_temperature_c": obs.get(BOILER_RETURN_K, float("nan")) - 273.15,
                "volume_flow_m3_h": obs.get(BOILER_VOLUME_FLOW_M3_S, float("nan")) * 3600,
                "inverse_temperature_c": None,
                "reason": "",
            } | self.component_action_adapter.boiler_diagnostic
            self.boiler_dispatch_records.append(record)
            if record["status"] == "fallback":
                logging.getLogger(__name__).warning("Boiler quantity mapping fallback: %s", record["reason"])
        return mapped

    def _enrich_decision_log_entry(self, entry: dict[str, object]) -> None:
        super()._enrich_decision_log_entry(entry)
        market = entry["market_id"]
        entry["interval_balancing"] = {
            name: {
                "energy": trader.trading_table_longtime[-1].get(f"balancing_energy_{market}", ""),
                "price": trader.trading_table_longtime[-1].get(f"cost_balancing_energy_{market}", ""),
            }
            for name, trader in self.traders.items()
            if name in self._consumer_names()
            and market in trader.agent_config["base_config"]["connections_markets"]
            and trader.trading_table_longtime
        }

    def _bidding_log_extra_fields(self, entry: dict[str, object]) -> dict[str, object]:
        market = str(entry["market_id"])
        is_settlement = (
            entry["product_type"] == self.min_product and entry["lead_time"] == 0 and float(entry["time"]) > 0
        )
        records = entry.get("settlement_records")
        if records is None:
            records = {
                name: trader.trading_table_longtime[-1]
                for name, trader in self.traders.items()
                if trader.trading_table_longtime
            }
        fields: dict[str, object] = {
            "market_id": market,
            "record_type": entry.get("record_type", "clearing"),
            "total_cleared_buy_qty": sum((entry.get("cleared_by_buyer") or {}).values()),
            "total_cleared_sell_qty": sum((entry.get("cleared_by_seller") or {}).values()),
            "settlement_start_s": float(entry["time"]) - self.min_product if is_settlement else "",
            "settlement_end_s": entry["time"] if is_settlement else "",
            "settlement_status": entry.get("settlement_status", "completed" if is_settlement else "not_applicable"),
        }
        energies = []
        for name, trader in sorted(self.traders.items()):
            connected = market in trader.agent_config["base_config"]["connections_markets"]
            record = records.get(name, {}) if is_settlement and connected else {}
            energy = record.get(f"balancing_energy_{market}", "")
            price = record.get(f"cost_balancing_energy_{market}", "")
            sell, buy = self._market_interval_quantities(trader, record, market) if record else ("", "")
            fields.update(
                {
                    f"settled_sell_{name}": sell,
                    f"settled_buy_{name}": buy,
                    f"settled_real_energy_pos_{name}": record.get("real_energy_pos", ""),
                    f"settled_real_energy_neg_{name}": record.get("real_energy_neg", ""),
                    f"settled_balancing_energy_{name}": energy,
                    f"settled_balancing_price_{name}": price,
                }
            )
            if trader.return_agent_type() != "system_operator" and connected:
                energies.append(energy)
        complete = is_settlement and bool(energies) and all(value != "" for value in energies)
        fields["settled_balancing_positive"] = sum(max(float(v), 0.0) for v in energies) if complete else ""
        fields["settled_balancing_negative"] = sum(min(float(v), 0.0) for v in energies) if complete else ""
        return fields

    @staticmethod
    def _market_interval_quantities(trader: Any, record: dict, market: str) -> tuple[object, object]:
        if isinstance(trader, (HeatExchangerAgent, HeatPumpAgent)):
            hot_market = trader.agent_config["base_config"]["connections_markets"][0]
            quantity = sum(record[f"{product}_{market}"] for product in trader.products)
            is_sell = (market == hot_market) == isinstance(trader, HeatPumpAgent)
            return (quantity, 0.0) if is_sell else (0.0, quantity)
        return record["cleared_energy_pos"], record["cleared_energy_neg"]

    def log_terminal_interval(self, episode_df: pd.DataFrame) -> None:
        """Reconstruct the final interval on copies; never settle the controller itself."""
        if not self._bidding_log_path or episode_df.empty or self.time <= 0:
            return
        if self.control_step != 0 or bool(episode_df["terminate_step"].iloc[-1]):
            return  # An incomplete interval must not be reported as fully settled.
        observation = self._observation_to_dict(episode_df.iloc[-1].to_dict())
        observation["time"] = self._source_aligned_scenario_time(float(self.time))
        observation["scenario_time"] = observation["time"]
        records = {}
        for name, trader in self.traders.items():
            observed = copy(trader)
            observed.observations = list(trader.observations)
            observed.trading_table = [dict(row) for row in trader.trading_table]
            observed.trading_table_longtime = [dict(row) for row in trader.trading_table_longtime]
            observed.get_state(observation, self.num_control_steps)
            record = dict(observed.trading_table[0])
            observed.trading_table_longtime.append(record)
            if trader.return_agent_type() != "system_operator":
                for market in trader.agent_config["base_config"]["connections_markets"]:
                    observed._billing({"system_id": market, "price_pos": 0.0, "price_neg": 0.0})
                    record[f"cost_balancing_energy_{market}"] = ""
            records[name] = record
        for market in self.markets:
            self._write_bidding_log_row(
                {
                    "market_id": market,
                    "time": self.time,
                    "scenario_time": observation["time"],
                    "product_type": self.min_product,
                    "lead_time": 0,
                    "record_type": "terminal_reconstruction",
                    "settlement_status": "reconstructed_no_price",
                    "settlement_records": records,
                }
            )

    def close_bidding_log(self) -> None:
        if self._bidding_log_file is not None:
            self._bidding_log_file.close()
