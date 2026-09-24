from __future__ import annotations

import json
from pathlib import Path

import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    BASELINE_MBC_ACTIONS,
    MBCActionMap,
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.eta_hnht_only.controller.mbc_controller import AGENT_CLASSES
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.heat_pump import HeatPumpAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.pricing_models import (
    heat_pump_pricing,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.quantity_models import heat_pump

CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "eta_heating_networks" / "controller" / "eta_heating_networks_mbc_agents.json"
)


def _definition() -> tuple[dict[str, object], dict[str, object]]:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    definition = next(agent for agent in config["agents"] if agent["name"] == "HeatPump1System")
    return definition, config["environment_specific"]


def _quantity_parameters(hot_temperature: float, cold_temperature: float) -> dict[str, object]:
    definition, _ = _definition()
    return {
        "model_parameters": definition["config"]["model_config"]["model_parameters"],
        "model_inputs": {
            "fReturnTemperature_hot": hot_temperature,
            "fReturnTemperature_cold": cold_temperature,
            "cleared_energy_pos": [0.0],
            "cleared_energy_neg": [0.0],
            "trading_time": 900,
            "product_type": 900,
            "product_allocation": 1.0,
        },
    }


def _agent() -> HeatPumpAgent:
    definition, environment = _definition()
    agent = HeatPumpAgent(definition["name"], definition["type"], definition["config"], environment)
    agent.setup_agent()
    inputs = definition["config"]["base_config"]["env_inputs"]
    agent.get_state(
        {
            "time": 0.0,
            "scenario_time": 0.0,
            inputs["fHeatFlowRate"]: 0.0,
            inputs["fElectricPower"]: 0.0,
            inputs["fReturnTemperature_hot"]: 55.0,
            inputs["fReturnTemperature_cold"]: 5.0,
            "price_electricity_00h": 0.2,
        },
        control_step=0,
    )
    return agent


def _trade(market: str, trade_type: str, quantity: float) -> dict[str, object]:
    return {
        "type": "trade_msg",
        "sender_id": market,
        "trade_type": trade_type,
        "product_type": 900,
        "product_lead_time": 0,
        "quantity": quantity,
        "price": 0.1,
    }


def test_heat_pump_is_registered_with_both_thermal_markets() -> None:
    definition, _ = _definition()

    assert AGENT_CLASSES["heat_pump"] is HeatPumpAgent
    assert definition["type"] == "heat_pump"
    assert definition["config"]["base_config"]["connections_markets"] == ["HNHT", "HNLT"]


def test_heat_pump_quantity_model_is_temperature_dependent_and_balanced() -> None:
    favorable = heat_pump(_quantity_parameters(55.0, 5.0))
    unfavorable = heat_pump(_quantity_parameters(65.0, -5.0))

    assert favorable["thermal_energy_heat"][0] > unfavorable["thermal_energy_heat"][0]
    assert favorable["electric_energy"][0] > 0
    assert favorable["thermal_energy_heat"][0] == pytest.approx(
        favorable["thermal_energy_cool"][0] + favorable["electric_energy"][0]
    )


def test_additional_heat_producer_sells_hnht_and_buys_hnlt() -> None:
    messages = heat_pump_pricing(
        {
            "model_parameters": {
                "name": "HeatPump1System",
                "markets": ["HNHT", "HNLT"],
                "additional_producer": True,
                "heating_use_case": True,
                "cost_operating_hours": 0.3,
                "cost_ramp_up": 0.07,
                "minimal_load": 0.2,
                "min_acceptance_ratio": 0.8,
            },
            "model_inputs": {
                "quantities": {
                    "thermal_energy_heat": [5.0],
                    "thermal_energy_cool": [4.0],
                    "electric_energy": [1.0],
                },
                "electricity_price": 0.2,
                "is_running": False,
                "product_type": 900,
                "product_lead_time": 0,
                "positive_market_limit": 0.3,
                "negative_market_limit": -0.3,
            },
        }
    )

    assert [(message["reciever_id"], message["order_type"]) for message in messages] == [
        ("HNHT", "sell"),
        ("HNLT", "buy"),
    ]
    assert messages[0]["id"] == messages[1]["id"]
    assert messages[0]["price"] == pytest.approx((0.2 + 0.3 * 0.25 + 0.07) / 5.0)
    assert messages[1]["price"] == 0.0


def test_heat_pump_requires_both_market_sides_for_physical_operation() -> None:
    agent = _agent()
    agent.process_msg(_trade("HNHT", "sell", 5.0))

    action = agent.set_actions()

    assert action["HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm"] == 0.0
    assert action["HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"] == 0.0


def test_heat_pump_uses_physically_limiting_cleared_market_side() -> None:
    agent = _agent()
    agent.process_msg(_trade("HNHT", "sell", 5.0))
    agent.process_msg(_trade("HNLT", "buy", 4.0))

    action = agent.set_actions()
    ideal_cop = (55.0 + 273.15) / (55.0 - 5.0)
    expected_heating_energy = min(5.0, 4.0 * ideal_cop / (ideal_cop - 1.0))

    assert action["HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm"] == 1.0
    assert action["HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"] == pytest.approx(
        expected_heating_energy * 4
    )


def test_heat_pump_action_adapter_uses_current_fmu_temperature_setpoint() -> None:
    raw = {
        "HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm": 1.0,
        "HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm": 20.0,
    }
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    mapped = dict(zip(BASELINE_MBC_ACTIONS, adapter.adapt(raw, {}), strict=True))

    assert mapped["HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm"] == 1.0
    assert mapped["HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"] == pytest.approx(338.15)
    assert MBCActionMap(list(BASELINE_MBC_ACTIONS)).action_space.high[-1] == pytest.approx(400.0)
