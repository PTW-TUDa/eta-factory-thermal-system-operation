from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.components.system_operator import (
    SystemOperatorAgent,
)
from eta_factory_thermal_system_operation.tests.helpers import make_observation


def _make_sys_op(experiment_config: dict) -> SystemOperatorAgent:
    cfg = {
        "base_config": {
            "connections_markets": ["HNHT"],
            "connections_traders": ["CHP1System", "CHP2System"],
            "env_inputs": {
                "fUpperTemperature": "HNHT_localState_fUpperTemperature",
                "fLowerTemperature": "HNHT_localState_fLowerTemperature",
                "bProductionModeActivated": "bProductionModeActivated",
            },
            "env_outputs": {},
        },
        "model_config": {
            "capacity_model": "thermal_network",
            "pricing_model": "thermal_network_pricing",
            "model_parameters": {
                "soc_range": [0, 1],
                "buy_product_allocation": [[1], [0, 0, 0]],
                "sell_product_allocation": [[1], [0, 0, 0]],
                "min_acceptance_ratio": 0,
                "target_temperature": 338.15,
                "target_temperature_heating": 329.15,
                "target_temperature_production": 341.15,
                "temperature_limits": [328.15, 342.15],
                "heat_capacity": 4180,
            },
        },
    }
    agent = SystemOperatorAgent("BufferStorage_HNHT", "system_operator", cfg, experiment_config)
    agent.setup_agent()
    return agent


def test_system_operator_set_actions_empty(experiment_config):
    agent = _make_sys_op(experiment_config)
    assert agent.set_actions() == {}


def test_balancing_energy_price_formula(experiment_config):
    agent = _make_sys_op(experiment_config)
    obs = make_observation(time=0)
    agent.get_state(obs, 0)
    agent.trading_table[0]["price_neg"] = 0.15
    agent.trading_table[0]["price_pos"] = 0.10
    msgs = agent.return_balancing_energy_price()
    assert len(msgs) == 2
    for msg in msgs:
        assert msg["type"] == "balancing_energy_msg"
        assert msg["price_pos"] == max(0, 0.15) + 0.3
        assert msg["price_neg"] == max(0, 0.10) + 0.3
