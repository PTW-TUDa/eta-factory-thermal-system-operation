from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from eta_factory_thermal_system_operation.utils.mbc_utils.base.messages import (
    balancing_energy_msg,
    order_msg,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_pump import HeatPumpAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.models.market_models import (
    double_auction_uniform_pricing,
)

CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "eta_heating_networks" / "controller" / "eta_heating_networks_mbc_agents.json"
)
PRODUCT = {"product_type": 900, "lead_time": 0}
HOT_TEMPERATURE_C = 55.0
COLD_TEMPERATURE_C = 5.0
HOT_TRADE_PRICE = 0.2
COLD_TRADE_PRICE = 0.05


def _agent() -> HeatPumpAgent:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    definition = next(agent for agent in config["agents"] if agent["name"] == "HeatPump1System")
    agent = HeatPumpAgent(
        definition["name"],
        definition["type"],
        definition["config"],
        config["environment_specific"],
    )
    agent.setup_agent()
    inputs = definition["config"]["base_config"]["env_inputs"]
    agent.get_state(
        {
            "time": 0.0,
            "scenario_time": 0.0,
            inputs["fHeatFlowRate"]: 0.0,
            inputs["fElectricPower"]: 0.0,
            inputs["fReturnTemperature_hot"]: HOT_TEMPERATURE_C,
            inputs["fReturnTemperature_cold"]: COLD_TEMPERATURE_C,
            "price_electricity_00h": 0.2,
        },
        control_step=1,
    )
    return agent


def _submitted_orders(agent: HeatPumpAgent) -> tuple[dict[str, Any], dict[str, Any]]:
    orders = agent.trade(PRODUCT)
    hot_order = next(order for order in orders if order["reciever_id"] == "HNHT")
    cold_order = next(order for order in orders if order["reciever_id"] == "HNLT")
    return hot_order, cold_order


def _trade(market: str, trade_type: str, quantity: float, price: float) -> dict[str, Any]:
    return {
        "type": "trade_msg",
        "sender_id": market,
        "reciever_id": "HeatPump1System",
        "trade_type": trade_type,
        "product_type": PRODUCT["product_type"],
        "product_lead_time": PRODUCT["lead_time"],
        "quantity": quantity,
        "price": price,
    }


def _cleared_quantities(
    case: str,
    hot_order: dict[str, Any],
    cold_order: dict[str, Any],
    source_to_sink: float,
) -> tuple[float, float]:
    hot = float(hot_order["quantity"])
    cold = float(cold_order["quantity"])
    compatible_sink = 0.5 * min(hot, cold * source_to_sink)
    quantities = {
        "A_full_both": (hot, cold),
        "B_cold_only": (0.0, cold),
        "C_hot_only": (hot, 0.0),
        "D_cold_partial": (hot, 0.8 * cold),
        "E_hot_partial": (0.8 * hot, cold),
        "F_compatible_partial": (compatible_sink, compatible_sink / source_to_sink),
        "F_incompatible_partial": (0.8 * hot, 0.8 * cold),
        "G_neither": (0.0, 0.0),
    }
    return quantities[case]


@pytest.mark.parametrize(
    "case",
    [
        "A_full_both",
        "B_cold_only",
        "C_hot_only",
        "D_cold_partial",
        "E_hot_partial",
        "F_compatible_partial",
        "F_incompatible_partial",
        "G_neither",
    ],
)
def test_heat_pump_independent_market_settlement_characterization(case: str) -> None:
    agent = _agent()
    hot_order, cold_order = _submitted_orders(agent)
    ideal_cop = (HOT_TEMPERATURE_C + 273.15) / (HOT_TEMPERATURE_C - COLD_TEMPERATURE_C)
    source_to_sink = ideal_cop / (ideal_cop - 1.0)
    hot_cleared, cold_cleared = _cleared_quantities(case, hot_order, cold_order, source_to_sink)

    assert hot_order["order_type"] == "sell"
    assert cold_order["order_type"] == "buy"
    assert hot_order["id"] == cold_order["id"]
    trade_messages = []
    if hot_cleared:
        trade_messages.append(_trade("HNHT", "sell", hot_cleared, HOT_TRADE_PRICE))
    if cold_cleared:
        trade_messages.append(_trade("HNLT", "buy", cold_cleared, COLD_TRADE_PRICE))
    original_trade_messages = deepcopy(trade_messages)
    for trade_message in trade_messages:
        agent.process_msg(trade_message)

    action = agent.set_actions()
    physical_sink = min(hot_cleared, cold_cleared * source_to_sink)
    physical_source = physical_sink * (1.0 - 1.0 / ideal_cop)
    expected_on = float(physical_sink > 0)
    expected_power = physical_sink * 3600 / agent.trading_time if physical_sink > 0 else 0.0

    assert agent.cleared_energy_for_market("HNHT") == pytest.approx(hot_cleared)
    assert agent.cleared_energy_for_market("HNLT") == pytest.approx(cold_cleared)
    assert agent.trading_table[0]["cleared_energy_pos"] == pytest.approx(hot_cleared)
    assert agent.trading_table[0]["cleared_energy_neg"] == pytest.approx(cold_cleared)
    assert action["HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm"] == expected_on
    assert action["HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"] == pytest.approx(expected_power)

    # Physical limiting does not reconcile or remove either economic trade.
    assert agent.cleared_energy_for_market("HNHT") == pytest.approx(hot_cleared)
    assert agent.cleared_energy_for_market("HNLT") == pytest.approx(cold_cleared)
    assert agent.trading_table[0]["price_900_HNHT"] == pytest.approx(HOT_TRADE_PRICE if hot_cleared else 0.0)
    assert agent.trading_table[0]["price_900_HNLT"] == pytest.approx(COLD_TRADE_PRICE if cold_cleared else 0.0)

    log = agent.trading_table[0].copy()
    log["real_energy_pos"] = physical_sink
    log["real_energy_neg"] = physical_source
    agent.trading_table_longtime.append(log)
    agent.process_msg(balancing_energy_msg("HNHTOperator", agent.name, "HNHT", 0.5, 0.1))
    agent.process_msg(balancing_energy_msg("HNLTOperator", agent.name, "HNLT", 0.7, 0.2))

    hot_imbalance = hot_cleared - physical_sink
    cold_imbalance = physical_source - cold_cleared
    hot_imbalance = 0.0 if abs(hot_imbalance) < 1e-12 else hot_imbalance
    cold_imbalance = 0.0 if abs(cold_imbalance) < 1e-12 else cold_imbalance
    settled = agent.trading_table_longtime[-1]
    assert settled["balancing_energy_HNHT"] == pytest.approx(hot_imbalance)
    assert settled["balancing_energy_HNLT"] == pytest.approx(cold_imbalance)
    assert settled["cost_balancing_energy_HNHT"] == pytest.approx(
        0.5 if hot_imbalance > 0 else 0.1 if hot_imbalance < 0 else 0.0
    )
    assert settled["cost_balancing_energy_HNLT"] == pytest.approx(
        0.7 if cold_imbalance > 0 else 0.2 if cold_imbalance < 0 else 0.0
    )
    assert trade_messages == original_trade_messages
    assert agent.cleared_energy_for_market("HNHT") == pytest.approx(hot_cleared)
    assert agent.cleared_energy_for_market("HNLT") == pytest.approx(cold_cleared)
    assert agent.set_actions() == action


def test_shared_order_id_does_not_coordinate_independent_market_clearing() -> None:
    agent = _agent()
    hot_order, cold_order = _submitted_orders(agent)
    hot_counterparty = order_msg(
        "HNHTConsumer",
        "HNHT",
        "buy",
        PRODUCT["product_type"],
        PRODUCT["lead_time"],
        hot_order["quantity"],
        0.3,
        0.0,
        None,
    )

    hot_trades = double_auction_uniform_pricing(
        {"model_parameters": {}, "model_inputs": {"order_book": [hot_order, hot_counterparty], "market_id": "HNHT"}}
    )
    cold_trades = double_auction_uniform_pricing(
        {"model_parameters": {}, "model_inputs": {"order_book": [cold_order], "market_id": "HNLT"}}
    )
    for trade in hot_trades + cold_trades:
        if trade["reciever_id"] == agent.name:
            agent.process_msg(trade)

    action = agent.set_actions()

    assert agent.cleared_energy_for_market("HNHT") == pytest.approx(hot_order["quantity"])
    assert agent.cleared_energy_for_market("HNLT") == 0.0
    assert action["HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm"] == 0.0
    assert action["HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"] == 0.0
    assert hot_order["id"] == cold_order["id"]


def test_full_bid_pair_is_physically_limited_by_a_different_cop_relation() -> None:
    agent = _agent()
    hot_order, cold_order = _submitted_orders(agent)
    agent.process_msg(_trade("HNHT", "sell", hot_order["quantity"], HOT_TRADE_PRICE))
    agent.process_msg(_trade("HNLT", "buy", cold_order["quantity"], COLD_TRADE_PRICE))

    action = agent.set_actions()
    physical_sink = action["HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"] * agent.trading_time / 3600

    assert physical_sink < hot_order["quantity"]
    assert agent.cleared_energy_for_market("HNHT") == pytest.approx(hot_order["quantity"])
    assert agent.cleared_energy_for_market("HNLT") == pytest.approx(cold_order["quantity"])


def test_hnht_limited_execution_assigns_hnlt_shortfall_to_cold_market() -> None:
    agent = _agent()
    _, cold_order = _submitted_orders(agent)
    hot_cleared = 1.0
    cold_cleared = float(cold_order["quantity"])
    hot_trade = _trade("HNHT", "sell", hot_cleared, HOT_TRADE_PRICE)
    cold_trade = _trade("HNLT", "buy", cold_cleared, COLD_TRADE_PRICE)
    original_trades = deepcopy([hot_trade, cold_trade])
    agent.process_msg(hot_trade)
    agent.process_msg(cold_trade)

    action = agent.set_actions()
    physical_sink = action["HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"] * agent.trading_time / 3600
    ideal_cop = (HOT_TEMPERATURE_C + 273.15) / (HOT_TEMPERATURE_C - COLD_TEMPERATURE_C)
    physical_source = physical_sink * (1.0 - 1.0 / ideal_cop)
    log = agent.trading_table[0].copy()
    log["real_energy_pos"] = physical_sink
    log["real_energy_neg"] = physical_source
    agent.trading_table_longtime.append(log)

    agent.process_msg(balancing_energy_msg("HNHTOperator", agent.name, "HNHT", 0.5, 0.1))
    agent.process_msg(balancing_energy_msg("HNLTOperator", agent.name, "HNLT", 0.7, 0.2))

    settled = agent.trading_table_longtime[-1]
    assert physical_sink == pytest.approx(hot_cleared)
    assert physical_source < cold_cleared
    assert settled["balancing_energy_HNHT"] == pytest.approx(0.0)
    assert settled["balancing_energy_HNLT"] == pytest.approx(physical_source - cold_cleared)
    assert settled["cost_balancing_energy_HNHT"] == 0.0
    assert settled["cost_balancing_energy_HNLT"] == 0.2
    assert [hot_trade, cold_trade] == original_trades
    assert agent.cleared_energy_for_market("HNHT") == pytest.approx(hot_cleared)
    assert agent.cleared_energy_for_market("HNLT") == pytest.approx(cold_cleared)
    assert agent.set_actions() == action
