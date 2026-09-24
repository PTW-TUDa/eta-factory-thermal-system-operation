from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.converter import ConverterAgent
from eta_factory_thermal_system_operation.tests.helpers import make_observation


def _make_trader(experiment_config: dict) -> ConverterAgent:
    cfg = {
        "base_config": {
            "connections_markets": ["HNHT"],
            "connections_traders": [],
            "env_inputs": {
                "fHeatEnergy": "HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy",
                "fReturnTemperature": "HNHT_localState_fLowerTemperature",
            },
            "env_outputs": {
                "bSetStatusOn": "HNHT_CHP1System_control_bSetStatusOnAlgorithm",
                "fSetPoint": "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm",
            },
        },
        "model_config": {
            "capacity_model": "heating_utility",
            "pricing_model": "heat_producer_pricing",
            "model_parameters": {
                "cost_operating_hours": 0.4,
                "cost_ramp_up": 0.22,
                "min_acceptance_ratio": 1,
                "product_allocation": [[0], [1, 1, 1]],
                "thermal_efficiencies": [[30.0, 60.0], [0.68, 0.55]],
                "electric_efficiencies": [[0.5, 1], [0.2, 0.27]],
                "nominal_fuel_power": 22.2,
                "minimal_load": 0.55,
                "bid_discretization": 1,
            },
        },
    }
    agent = ConverterAgent("CHP1System", "converter", cfg, experiment_config)
    agent.setup_agent()
    return agent


def test_trading_table_log_uses_copy(experiment_config):
    agent = _make_trader(experiment_config)
    obs0 = make_observation(time=0, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 0.0})
    agent.get_state(obs0, 0)
    agent.trading_table[0]["cleared_energy_pos"] = 99.0
    log = agent.trading_table_longtime[-1]
    assert log["cleared_energy_pos"] != 99.0


def test_scenario_time_key_is_correct(experiment_config):
    agent = _make_trader(experiment_config)
    obs0 = make_observation(time=0, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 0.0})
    agent.get_state(obs0, 0)
    log = agent.trading_table_longtime[-1]
    assert "scenario_time" in log
    assert "scneario_time" not in log


def test_billing_guard_no_crash_on_empty_longtime(experiment_config):
    agent = _make_trader(experiment_config)
    msg = {"type": "balancing_energy_msg", "system_id": "HNHT", "price_pos": 0.5, "price_neg": 0.1}
    agent.process_msg(msg)


def test_clearing_retains_product_and_market_specific_quantity_and_price(experiment_config):
    agent = _make_trader(experiment_config)
    agent.process_msg(
        {
            "type": "trade_msg",
            "sender_id": "HNHT",
            "trade_type": "sell",
            "product_type": 900,
            "product_lead_time": 0,
            "quantity": 2.0,
            "price": 0.2,
        }
    )
    agent.process_msg(
        {
            "type": "trade_msg",
            "sender_id": "HNHT",
            "trade_type": "sell",
            "product_type": 900,
            "product_lead_time": 0,
            "quantity": 1.0,
            "price": 0.5,
        }
    )

    assert agent.trading_table[0]["cleared_energy_pos"] == 3.0
    assert agent.cleared_energy_for_market("HNHT") == 3.0
    assert agent.trading_table[0]["price_900_HNHT"] == 0.3


def test_energy_controlled_mode_set_actions(experiment_config):
    experiment_config["is_power_controlled"] = False
    agent = _make_trader(experiment_config)
    obs0 = make_observation(time=0, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 0.0})
    agent.get_state(obs0, 0)
    obs1 = make_observation(time=30, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 1.0})
    agent.get_state(obs1, 1)
    agent.trading_table[0]["cleared_energy_pos"] = 5.0
    action = agent.set_actions()
    assert action["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] == 1.0
    assert action["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] > 0
