from __future__ import annotations

import csv
import json
import logging
import os
import pathlib
from typing import TYPE_CHECKING

import numpy as np
from eta_ctrl.agents.rule_based import RuleBased

from eta_factory_thermal_system_operation.utils.mbc_utils.components.consumer import ConsumerAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.converter import ConverterAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_exchanger import HeatExchangerAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_pump import HeatPumpAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.market import MarketAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.storage import StorageAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.system_operator import (
    SystemOperatorAgent,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.components.trader import TraderAgent

if TYPE_CHECKING:
    from typing import Any

    from stable_baselines3.common.base_class import BasePolicy
    from stable_baselines3.common.vec_env import VecEnv

AGENT_CLASSES: dict[str, type] = {
    "market": MarketAgent,
    "converter": ConverterAgent,
    "storage": StorageAgent,
    "consumer": ConsumerAgent,
    "system_operator": SystemOperatorAgent,
    "heat_exchanger": HeatExchangerAgent,
    "heat_pump": HeatPumpAgent,
}
logger = logging.getLogger(__name__)

# Not loaded from agents JSON (keys are absent in shipped configs); change here if needed.
PROJECTION_HIGH_THRESHOLD_C = 70.0
PROJECTION_LOW_SETPOINT_C = 59.0
FEED_TEMPERATURE_HNHT_DEFAULT_C = 65.0
CLEARING_ORDERS = {"forward_first", "near_term_first"}


class MBCController(RuleBased):
    """ETA-ctrl-native transactive MBC controller with JSON-driven agent architecture."""

    def __init__(self, policy: type[BasePolicy], env: VecEnv, verbose: int = 1, **kwargs: Any):
        super().__init__(policy=policy, env=env, verbose=verbose, **kwargs)
        self.action_names = self.env.envs[0].state_config.actions
        self.observation_names = self.env.envs[0].state_config.observations

        configured_agents_path = os.environ.get("MBC_AGENTS_CONFIG_PATH")
        if configured_agents_path:
            agents_config_path = pathlib.Path(configured_agents_path)
        else:
            agents_config_path = pathlib.Path(__file__).parent / "eta_hnht_only_mbc_agents.json"
        self._validate_expected_config_mode(os.environ.get("MBC_EXPECT_MODE"), agents_config_path)
        with agents_config_path.open() as f:
            self.config = json.load(f)
        logger.info("Loaded MBC agents config: %s", agents_config_path.resolve())
        if "scenario_data_dir" not in self.config["environment_specific"]:
            configured_data_dir = os.environ.get("MBC_SCENARIO_DATA_DIR")
            default_data_dir = pathlib.Path(__file__).resolve().parents[1] / "data"
            self.config["environment_specific"]["scenario_data_dir"] = str(
                pathlib.Path(configured_data_dir) if configured_data_dir else default_data_dir
            )

        _env = self.config["environment_specific"]
        if "mbc_observation_mode" not in _env:
            _env["mbc_observation_mode"] = (
                "live" if os.environ.get("MBC_EXPECT_MODE", "").strip().lower() == "live" else "sim"
            )

        self.products = dict(
            zip(
                self.config["environment_specific"]["products"][0],
                self.config["environment_specific"]["products"][1],
                strict=False,
            )
        )
        self.clearing_order = str(_env.get("clearing_order", "forward_first"))
        if self.clearing_order not in CLEARING_ORDERS:
            raise ValueError(f"clearing_order must be one of {sorted(CLEARING_ORDERS)}, not {self.clearing_order!r}")
        self.sampling_time = int(self.config["environment_specific"]["sampling_time"])
        self.projection_high_threshold = PROJECTION_HIGH_THRESHOLD_C
        self.projection_low_setpoint = PROJECTION_LOW_SETPOINT_C
        self.direct_setpoint_mode = False
        self.continuous_feed_setpoint_mode = False
        self.feed_temperature_hnht = FEED_TEMPERATURE_HNHT_DEFAULT_C
        self.min_product = min(self.products.keys())
        self.num_trading_steps = int(max(self.products.keys()) / self.min_product)
        self.num_control_steps = int(self.min_product / self.sampling_time)
        self.trading_step = 0
        self.control_step = 0
        self.time = 0

        self.markets: dict[str, MarketAgent] = {}
        self.traders: dict[str, TraderAgent] = {}
        for agent in self.config["agents"]:
            name = agent["name"]
            agent_type = agent["type"]
            cfg = agent["config"]
            cls = AGENT_CLASSES.get(agent_type)
            if cls is None:
                raise ValueError(f"Unknown agent type: {agent_type}")
            obj = cls(name, agent_type, cfg, self.config["environment_specific"])
            if agent_type == "market":
                self.markets[name] = obj
            else:
                self.traders[name] = obj
            obj.setup_agent()
        self._forecast_source_origin = self._find_forecast_source_origin()

        self.bidding_history: list[dict[str, object]] = []
        self._bidding_log_path = os.environ.get("MBC_BIDDING_LOG_PATH")
        self._bidding_log_file = None
        self._bidding_log_writer = None

    @staticmethod
    def _validate_expected_config_mode(expected_mode: str | None, agents_config_path: pathlib.Path) -> None:
        if not expected_mode:
            return

        mode = expected_mode.strip().lower()
        filename = agents_config_path.name.lower()

        if mode == "live" and "_live" not in filename:
            raise ValueError(
                f"Expected LIVE MBC agents config, got {agents_config_path.name!r}. "
                "Set MBC_AGENTS_CONFIG_PATH to a *_live.json config or start via experiments.mbc.live."
            )
        if mode == "sim" and "_live" in filename:
            raise ValueError(
                f"Expected SIM MBC agents config, got {agents_config_path.name!r}. "
                "Set MBC_AGENTS_CONFIG_PATH to a simulation config or start via experiments.mbc.evaluate."
            )

    def control_rules(self, observation: np.ndarray | dict[str, object]) -> np.ndarray:  # noqa: PLR0912
        obs = self._observation_to_dict(observation)
        local_time = float(self.time)
        market_contract = getattr(self, "market_episode_contract", None)
        if market_contract is not None:
            market_contract.before_decision(local_time)
        source_aligned_time = self._source_aligned_scenario_time(local_time)
        scenario_time = self._resolve_scenario_time(obs, source_aligned_time)
        # Align forecast queries with the scenario timeline (important for random time slices).
        obs["time"] = scenario_time
        obs["scenario_time"] = scenario_time
        action = dict.fromkeys(self.action_names, 0.0)

        for trader in self.traders.values():
            trader.get_state(obs, self.control_step)

        if self.control_step == 0:
            decision_entries: list[dict[str, object]] = []
            tradable = (
                self.products
                if self.trading_step == 0
                else {p: lead for p, lead in self.products.items() if self.trading_step % (p / self.min_product) == 0}
            )
            for product in self._ordered_product_types(tradable):
                for lead_time in self._ordered_lead_times(tradable[product]):
                    if market_contract is not None and not market_contract.allow_offer(local_time, product, lead_time):
                        continue
                    for trader in self.traders.values():
                        for msg in trader.trade({"product_type": product, "lead_time": lead_time}):
                            self.markets[msg["reciever_id"]].process_msg(msg)
                    for market in self.markets.values():
                        for msg in market.clear({"product_type": product, "lead_time": lead_time}, self.time):
                            self.traders[msg["reciever_id"]].process_msg(msg)
                        if market.trading_table_longtime:
                            entry = market.trading_table_longtime[-1].copy()
                            entry["market_id"] = market.name
                            entry["scenario_time"] = scenario_time
                            self.bidding_history.append(entry)
                            decision_entries.append(entry)
            for trader in self.traders.values():
                if trader.return_agent_type() == "system_operator":
                    for msg in trader.return_balancing_energy_price():
                        self.traders[msg["reciever_id"]].process_msg(msg)
            for entry in decision_entries:
                self._enrich_decision_log_entry(entry)
                self._write_bidding_log_row(entry)
            self.trading_step = (self.trading_step + 1) % self.num_trading_steps

        for trader in self.traders.values():
            trader_action = trader.set_actions()
            for key, value in trader_action.items():
                if key in action:
                    action[key] = value

        if self.continuous_feed_setpoint_mode:
            for key in (
                "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm",
                "HNHT_CHP2System_setSetPoint_fSetPointAlgorithm",
                "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm",
            ):
                if key in action:
                    action[key] = self.feed_temperature_hnht

        self.control_step = (self.control_step + 1) % self.num_control_steps
        self.time += self.sampling_time
        if self.direct_setpoint_mode:
            return self._to_direct_action_vector(action)
        return self._to_mbc_action_vector(action)

    def _ordered_product_types(self, products: dict[int, list[int]]) -> list[int]:
        return sorted(products, reverse=self.clearing_order == "forward_first")

    def _ordered_lead_times(self, lead_times: list[int]) -> list[int]:
        return sorted(lead_times, reverse=self.clearing_order == "forward_first")

    def _write_bidding_log_row(self, entry: dict[str, object]) -> None:
        if not self._bidding_log_path:
            return
        extra_fields = self._bidding_log_extra_fields(entry)
        if self._bidding_log_file is None:
            path = pathlib.Path(self._bidding_log_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            self._bidding_log_file = path.open("w", newline="", encoding="utf-8")
            self._bidding_log_writer = csv.writer(self._bidding_log_file)
            trader_names = sorted(self.traders.keys())
            header = [
                "time",
                "scenario_time",
                "product_type",
                "lead_time",
                "total_buy_qty",
                "total_sell_qty",
                "n_buy_orders",
                "n_sell_orders",
                "clearing_price",
                "total_cleared_qty",
                "max_buy_price",
                "min_sell_price",
            ]
            for n in trader_names:
                header.extend([f"cleared_sell_{n}", f"cleared_buy_{n}", f"buy_bid_{n}", f"sell_bid_{n}"])
            for n in self._consumer_names():
                header.extend(
                    [
                        f"forecast_point_kw_{n}",
                        f"forecast_market_demand_kw_{n}",
                        f"actual_target_kw_{n}",
                        f"forecast_provider_id_{n}",
                        f"forecast_model_version_{n}",
                        f"forecast_status_{n}",
                        f"forecast_fallback_from_{n}",
                        f"forecast_information_cutoff_s_{n}",
                        f"forecast_target_start_s_{n}",
                        f"forecast_target_end_s_{n}",
                        f"interval_balancing_energy_{n}",
                        f"interval_balancing_price_{n}",
                    ]
                )
            header.extend(extra_fields)
            self._bidding_log_writer.writerow(header)
        trader_names = sorted(self.traders.keys())
        row = [
            entry.get("time", ""),
            entry.get("scenario_time", ""),
            entry.get("product_type", ""),
            entry.get("lead_time", ""),
            entry.get("total_buy_qty", 0),
            entry.get("total_sell_qty", 0),
            entry.get("n_buy_orders", 0),
            entry.get("n_sell_orders", 0),
            entry.get("clearing_price") if entry.get("clearing_price") is not None else "",
            entry.get("total_cleared_qty", 0),
            entry.get("max_buy_price") if entry.get("max_buy_price") is not None else "",
            entry.get("min_sell_price") if entry.get("min_sell_price") is not None else "",
        ]
        cleared_seller = entry.get("cleared_by_seller") or {}
        cleared_buyer = entry.get("cleared_by_buyer") or {}
        buy_bid = entry.get("buy_by_sender") or {}
        sell_bid = entry.get("sell_by_sender") or {}
        for n in trader_names:
            row.append(cleared_seller.get(n, 0))
            row.append(cleared_buyer.get(n, 0))
            row.append(buy_bid.get(n, 0))
            row.append(sell_bid.get(n, 0))
        forecasts = entry.get("forecast_diagnostics") or {}
        balancing = entry.get("interval_balancing") or {}
        for n in self._consumer_names():
            forecast = forecasts.get(n) or {}
            interval = balancing.get(n) or {}
            row.extend(
                [
                    forecast.get("forecast_point_kw", ""),
                    forecast.get("forecast_market_demand_kw", ""),
                    forecast.get("actual_target_kw", ""),
                    forecast.get("forecast_provider_id", ""),
                    forecast.get("forecast_model_version", ""),
                    forecast.get("forecast_status", ""),
                    forecast.get("forecast_fallback_from", ""),
                    forecast.get("forecast_information_cutoff_s", ""),
                    forecast.get("forecast_target_start_s", ""),
                    forecast.get("forecast_target_end_s", ""),
                    interval.get("energy", ""),
                    interval.get("price", ""),
                ]
            )
        row.extend(extra_fields.values())
        self._bidding_log_writer.writerow(row)
        self._bidding_log_file.flush()

    def _bidding_log_extra_fields(self, entry: dict[str, object]) -> dict[str, object]:
        """Allow use-case logging extensions without changing the HNHT CSV schema."""
        return {}

    def _consumer_names(self) -> list[str]:
        return sorted(name for name, trader in self.traders.items() if isinstance(trader, ConsumerAgent))

    def _enrich_decision_log_entry(self, entry: dict[str, object]) -> None:
        product = {
            "product_type": int(entry["product_type"]),
            "lead_time": int(entry["lead_time"]),
        }
        entry["forecast_diagnostics"] = {
            name: trader.forecast_diagnostics(product)
            for name, trader in self.traders.items()
            if isinstance(trader, ConsumerAgent)
        }
        entry["interval_balancing"] = {
            name: {
                "energy": trader.trading_table_longtime[-1].get("balancing_energy_HNHT", ""),
                "price": trader.trading_table_longtime[-1].get("cost_balancing_energy_HNHT", ""),
            }
            for name, trader in self.traders.items()
            if isinstance(trader, ConsumerAgent) and trader.trading_table_longtime
        }

    def _observation_to_dict(self, observation: np.ndarray | dict[str, object]) -> dict[str, float]:
        obs_dict: dict[str, float] = {}
        if isinstance(observation, dict):
            for key, val in observation.items():
                if isinstance(val, np.ndarray):
                    obs_dict[key] = float(np.asarray(val).reshape(-1)[0]) if val.size else 0.0
                else:
                    obs_dict[key] = float(val)
            return obs_dict
        for key, val in zip(self.observation_names, observation, strict=False):
            if isinstance(val, np.ndarray):
                obs_dict[key] = float(np.asarray(val).reshape(-1)[0]) if val.size else 0.0
            else:
                obs_dict[key] = float(val)
        return obs_dict

    @staticmethod
    def _resolve_scenario_time(observation: dict[str, float], fallback_time: float) -> float:
        scenario_time = observation.get("scenario_time", fallback_time)
        if np.isnan(scenario_time):
            return fallback_time
        return float(scenario_time)

    def _find_forecast_source_origin(self):
        for trader in self.traders.values():
            data_source = getattr(trader, "forecast_data_source", None)
            if data_source is not None and data_source.time_origin is not None:
                return data_source.time_origin
        return None

    def _source_aligned_scenario_time(self, elapsed_time_s: float) -> float:
        if self._forecast_source_origin is None:
            return elapsed_time_s
        environment = self.env.envs[0]
        scenario_manager = getattr(environment, "scenario_manager", None)
        scenario_offset = getattr(environment, "_scenario_offset", None)
        if scenario_manager is None or scenario_offset is None or scenario_manager.scenarios.empty:
            return elapsed_time_s
        scenario_start = scenario_manager.scenarios.index[int(scenario_offset)]
        if hasattr(scenario_start, "to_pydatetime"):
            scenario_start = scenario_start.to_pydatetime()
        offset_s = (scenario_start - self._forecast_source_origin).total_seconds()
        return offset_s + elapsed_time_s

    def _to_mbc_action_vector(self, action: dict[str, float]) -> np.ndarray:
        chp1_on = action.get("HNHT_CHP1System_control_bSetStatusOnAlgorithm", 0) > 0.5
        chp2_on = action.get("HNHT_CHP2System_control_bSetStatusOnAlgorithm", 0) > 0.5
        boiler_on = action.get("HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm", 0) > 0.5
        chp1_sp = action.get("HNHT_CHP1System_setSetPoint_fSetPointAlgorithm", 0)
        chp2_sp = action.get("HNHT_CHP2System_setSetPoint_fSetPointAlgorithm", 0)
        boiler_sp = action.get("HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm", 0)
        vsi_on = action.get("HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm", 0) > 0.5
        vsi_loading = action.get("HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm", 0) > 0.5
        chp1 = 0 if not chp1_on else (2 if chp1_sp >= self.projection_high_threshold else 1)
        chp2 = 0 if not chp2_on else (2 if chp2_sp >= self.projection_high_threshold else 1)
        boiler = 0 if not boiler_on else (2 if boiler_sp >= self.projection_high_threshold else 1)
        vsi = 1 if not vsi_on else (2 if vsi_loading else 0)
        return np.asarray([chp1, chp2, boiler, vsi], dtype=np.int64)

    def _to_direct_action_vector(self, action: dict[str, float]) -> np.ndarray:
        direct_action = {
            "HNHT_CHP1System_control_bSetStatusOnAlgorithm": int(
                action.get("HNHT_CHP1System_control_bSetStatusOnAlgorithm", 0.0) > 0.5
            ),
            "HNHT_CHP2System_control_bSetStatusOnAlgorithm": int(
                action.get("HNHT_CHP2System_control_bSetStatusOnAlgorithm", 0.0) > 0.5
            ),
            "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm": int(
                action.get("HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm", 0.0) > 0.5
            ),
            "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm": int(
                action.get("HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm", 0.0) > 0.5
            ),
            "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm": int(
                action.get("HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm", 0.0) > 0.5
            ),
            "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm": int(
                np.clip(
                    action.get("HNHT_CHP1System_setSetPoint_fSetPointAlgorithm", self.projection_low_setpoint), 0, 100
                )
            ),
            "HNHT_CHP2System_setSetPoint_fSetPointAlgorithm": int(
                np.clip(
                    action.get("HNHT_CHP2System_setSetPoint_fSetPointAlgorithm", self.projection_low_setpoint), 0, 100
                )
            ),
            "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm": int(
                np.clip(
                    action.get(
                        "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm", self.projection_low_setpoint
                    ),
                    0,
                    100,
                )
            ),
        }
        return np.asarray([direct_action[name] for name in self.action_names], dtype=np.int64)
