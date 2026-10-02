from __future__ import annotations

import pytest

from eta_factory_thermal_system_operation.tests.helpers import make_observation
from eta_factory_thermal_system_operation.utils.mbc_utils.components import (
    converter as converter_module,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.components.converter import ConverterAgent


def _make_converter(
    experiment_config: dict, electric_power_key: str = "eta_without_hnht_electric_power"
) -> ConverterAgent:
    cfg = {
        "base_config": {
            "connections_markets": ["HNHT"],
            "connections_traders": [],
            "env_inputs": {
                "fHeatEnergy": "HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy",
                "fReturnTemperature": "HNHT_localState_fLowerTemperature",
                "fElectricPower": electric_power_key,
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


def test_converter_get_state_uses_cumulative_energy(experiment_config):
    agent = _make_converter(experiment_config)
    obs0 = make_observation(time=0, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 10.0})
    obs1 = make_observation(time=30, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 13.5})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)
    assert agent.trading_table[0]["real_energy_pos"] == 3.5


def test_converter_get_state_negative_energy_difference(experiment_config):
    agent = _make_converter(experiment_config)
    obs0 = make_observation(time=0, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 10.0})
    obs1 = make_observation(time=30, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 7.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)
    assert agent.trading_table[0]["real_energy_neg"] == 3.0


def test_converter_trade_returns_sell_orders(experiment_config):
    agent = _make_converter(experiment_config)
    obs = make_observation(time=0, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 0.0})
    agent.get_state(obs, 0)
    msgs = agent.trade({"product_type": 3600, "lead_time": 0})
    assert all(m["order_type"] == "sell" for m in msgs)
    assert all(m["reciever_id"] == "HNHT" for m in msgs)


def test_heating_converter_requires_configured_electric_power_input(experiment_config):
    agent = _make_converter(experiment_config)
    del agent.agent_config["base_config"]["env_inputs"]["fElectricPower"]
    obs = make_observation(time=0, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 0.0})
    agent.get_state(obs, 0)

    with pytest.raises(KeyError, match="fElectricPower"):
        agent.trade({"product_type": 3600, "lead_time": 0})


def test_cooling_converter_does_not_require_electric_power_input(experiment_config):
    config = {
        "base_config": {
            "connections_markets": ["HNLT"],
            "connections_traders": [],
            "env_inputs": {"fHeatEnergy": "HNLT_OCTM_fHeatEnergy"},
            "env_outputs": {},
        },
        "model_config": {
            "capacity_model": "cooling_utility",
            "pricing_model": "cool_producer_pricing",
            "model_parameters": {
                "min_acceptance_ratio": 0.0,
                "product_allocation": [[0], [1, 1, 1]],
                "nominal_thermal_power": 100.0,
                "willingness_to_pay_ratio": 1.0,
                "physical_heat_flow_direction": "withdrawal_positive",
            },
        },
    }
    agent = ConverterAgent("OuterCapillaryTubeMatsSystem", "converter", config, experiment_config)
    agent.setup_agent()
    obs = make_observation(time=0, HNLT_OCTM_fHeatEnergy=0.0)
    agent.get_state(obs, 0)

    messages = agent.trade({"product_type": 3600, "lead_time": 0})

    assert "fElectricPower" not in config["base_config"]["env_inputs"]
    assert all(message["order_type"] == "buy" for message in messages)
    assert all(message["reciever_id"] == "HNLT" for message in messages)


def test_converter_uses_explicit_constant_price_regime(experiment_config, monkeypatch):
    exp = {
        **experiment_config,
        "price_regime": "constant",
        "constant_prices": {
            "electricity_eur_per_kwh": 0.25,
            "fuel_eur_per_kwh": 0.08,
            "feed_in_eur_per_kwh": 0.12,
            "self_consumption_eur_per_kwh": 0.04,
        },
    }
    captured = {}

    def capture_pricing(parameters):
        captured.update(parameters["model_inputs"])
        return []

    monkeypatch.setattr(converter_module, "heat_producer_pricing", capture_pricing)
    agent = _make_converter(exp)
    obs = make_observation(time=0, **{"HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy": 0.0})
    agent.get_state(obs, 0)

    agent.trade({"product_type": 3600, "lead_time": 0})

    assert captured["electricity_price"] == 0.25
    assert captured["fuel_price"] == 0.08
    assert captured["chp_renumeration"] == 0.12
