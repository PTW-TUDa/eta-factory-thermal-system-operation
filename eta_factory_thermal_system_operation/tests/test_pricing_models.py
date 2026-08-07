from __future__ import annotations

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.pricing_models import (
    demand_pricing,
    heat_producer_pricing,
    thermal_network_pricing,
)


def test_heat_producer_pricing_returns_sell_orders():
    params = {
        "model_parameters": {
            "cost_operating_hours": 0.4,
            "cost_ramp_up": 0.22,
            "min_acceptance_ratio": 1.0,
            "minimal_load": 0.55,
            "markets": ["HNHT"],
            "name": "CHP1System",
        },
        "model_inputs": {
            "quantities": {
                "thermal_energy": np.array([3.0]),
                "fuel_energy": np.array([5.0]),
                "electric_energy": np.array([-1.0]),
            },
            "product_type": 900,
            "product_lead_time": 0,
            "fuel_price": 0.08,
            "electricity_price": 0.2,
            "electricity_demand": 0.0,
            "chp_renumeration": 0.0,
            "is_running": True,
            "positive_market_limit": 0.3,
            "negative_market_limit": -0.3,
        },
    }
    msgs = heat_producer_pricing(params)
    assert len(msgs) > 0
    assert all(m["order_type"] == "sell" for m in msgs)
    assert all(-0.3 <= m["price"] <= 0.3 for m in msgs)


def test_demand_pricing_positive_demand_returns_buy_order():
    """Consumer with positive thermal_energy (needs heat) submits a buy order."""
    params = {
        "model_parameters": {"min_acceptance_ratio": 0, "markets": ["HNHT"], "name": "StaticHeating"},
        "model_inputs": {
            "quantities": {"thermal_energy": np.array([2.0])},
            "product_type": 900,
            "product_lead_time": 0,
            "positive_market_limit": 0.3,
            "negative_market_limit": -0.3,
        },
    }
    msgs = demand_pricing(params)
    assert len(msgs) == 1
    assert msgs[0]["order_type"] == "buy"
    assert msgs[0]["quantity"] == 2.0
    assert msgs[0]["price"] == 0.3


def test_demand_pricing_negative_demand_returns_sell_order():
    """Consumer with negative thermal_energy (surplus) submits a sell order."""
    params = {
        "model_parameters": {"min_acceptance_ratio": 0, "markets": ["HNHT"], "name": "StaticHeating"},
        "model_inputs": {
            "quantities": {"thermal_energy": np.array([-2.0])},
            "product_type": 900,
            "product_lead_time": 0,
            "positive_market_limit": 0.3,
            "negative_market_limit": -0.3,
        },
    }
    msgs = demand_pricing(params)
    assert len(msgs) == 1
    assert msgs[0]["order_type"] == "sell"
    assert msgs[0]["quantity"] == 2.0
    assert msgs[0]["price"] == -0.3


def test_thermal_network_pricing_returns_order():
    params = {
        "model_parameters": {"soc_range": [0, 1], "min_acceptance_ratio": 0, "markets": ["HNHT"], "name": "Buffer"},
        "model_inputs": {
            "quantities": {"thermal_energy": 5.0, "soc": 0.5},
            "product_type": 900,
            "product_lead_time": 0,
            "positive_market_limit": 0.3,
            "negative_market_limit": -0.3,
        },
    }
    msgs = thermal_network_pricing(params)
    assert len(msgs) == 1
    assert msgs[0]["order_type"] == "buy"
