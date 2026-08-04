from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.messages import order_msg
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.market import MarketAgent


def _make_market(experiment_config: dict) -> MarketAgent:
    cfg = {
        "base_config": {"connections_markets": [], "connections_traders": [], "env_inputs": {}, "env_outputs": {}},
        "pricing_config": {"model_type": "double_auction_uniform_pricing", "model_parameters": {}},
    }
    agent = MarketAgent("HNHT", "market", cfg, experiment_config)
    agent.setup_agent()
    return agent


def test_market_ignores_zero_quantity_orders(experiment_config):
    market = _make_market(experiment_config)
    msg = order_msg("CHP1", "HNHT", "sell", 900, 0, 0.0, 0.1, 0, None)
    market.process_msg(msg)
    assert market.order_books[900][0] == []


def test_market_accepts_nonzero_orders(experiment_config):
    market = _make_market(experiment_config)
    msg = order_msg("CHP1", "HNHT", "sell", 900, 0, 5.0, 0.1, 0, None)
    market.process_msg(msg)
    assert len(market.order_books[900][0]) == 1


def test_market_clear_returns_trades_and_logs(experiment_config):
    market = _make_market(experiment_config)
    market.process_msg(order_msg("buyer", "HNHT", "buy", 900, 0, 5.0, 0.25, 0, None))
    market.process_msg(order_msg("seller", "HNHT", "sell", 900, 0, 5.0, 0.10, 0, None))
    trades = market.clear({"product_type": 900, "lead_time": 0}, 100.0)
    assert len(trades) > 0
    assert market.order_books[900][0] == []
    assert len(market.trading_table_longtime) == 1
    assert market.trading_table_longtime[0]["time"] == 100.0
