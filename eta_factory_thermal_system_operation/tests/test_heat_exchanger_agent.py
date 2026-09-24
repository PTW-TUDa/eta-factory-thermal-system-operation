from __future__ import annotations

import json
from pathlib import Path

import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    BASELINE_MBC_ACTIONS,
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.eta_hnht_only.controller.mbc_controller import AGENT_CLASSES
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.heat_exchanger import (
    HeatExchangerAgent,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.pricing_models import (
    heat_exchanger_pricing,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.quantity_models import (
    heat_exchanger,
)

CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "eta_heating_networks" / "controller" / "eta_heating_networks_mbc_agents.json"
)


def _definition() -> tuple[dict[str, object], dict[str, object]]:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    definition = next(agent for agent in config["agents"] if agent["name"] == "HeatExchanger1System")
    return definition, config["environment_specific"]


def test_heat_exchanger_is_registered_with_both_thermal_markets() -> None:
    definition, _ = _definition()

    assert AGENT_CLASSES["heat_exchanger"] is HeatExchangerAgent
    assert definition["type"] == "heat_exchanger"
    assert definition["config"]["base_config"]["connections_markets"] == ["HNHT", "HNLT"]


def test_heat_exchanger_quantity_model_returns_plausible_available_energy() -> None:
    quantities = heat_exchanger(
        {
            "model_parameters": {
                "max_capacity_flow_hot": 2.9,
                "max_capacity_flow_cold": 3.8,
                "heat_transfer_coefficient": 1.49,
                "heat_exchanger_area": 1.12,
                "heating_use_case": True,
            },
            "model_inputs": {
                "fFeedTemperature_hot": 60.0,
                "fReturnTemperature_cold": 35.0,
                "cleared_energy_pos": [0.0],
                "cleared_energy_neg": [0.0],
                "trading_time": 900,
                "product_type": 900,
                "product_allocation": 1.0,
            },
        }
    )

    assert 0.0 < quantities["thermal_energy"][0] < 20.0


def test_sole_provider_heating_case_only_sells_to_hnlt() -> None:
    messages = heat_exchanger_pricing(
        {
            "model_parameters": {
                "name": "HeatExchanger1System",
                "markets": ["HNHT", "HNLT"],
                "additional_producer": False,
                "heating_use_case": True,
                "min_acceptance_ratio": 0.5,
            },
            "model_inputs": {
                "quantities": {"thermal_energy": [5.0]},
                "product_type": 900,
                "product_lead_time": 0,
                "positive_market_limit": 0.3,
                "negative_market_limit": -0.3,
            },
        }
    )

    assert [(msg["reciever_id"], msg["order_type"]) for msg in messages] == [("HNLT", "sell")]


def test_hnlt_clearing_drives_hex_action_and_temperature_adapter() -> None:
    definition, environment = _definition()
    agent = HeatExchangerAgent(
        definition["name"],
        definition["type"],
        definition["config"],
        environment,
    )
    agent.setup_agent()
    agent.process_msg(
        {
            "type": "trade_msg",
            "sender_id": "HNLT",
            "trade_type": "sell",
            "product_type": 900,
            "product_lead_time": 0,
            "quantity": 2.5,
            "price": 0.1,
        }
    )

    raw = agent.set_actions()
    assert raw["HNHT_HNLT_HeatExchanger1System_control_bSetStatusOnAlgorithm"] == 1.0
    assert raw["HNHT_HNLT_HeatExchanger1System_setSetPoint_fSetPointAlgorithm"] == 10.0

    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    heating = dict(zip(BASELINE_MBC_ACTIONS, adapter.adapt(raw, {"bProductionModeActivated": 0.0}), strict=True))
    production = dict(zip(BASELINE_MBC_ACTIONS, adapter.adapt(raw, {"bProductionModeActivated": 1.0}), strict=True))
    assert heating["HNHT_HNLT_HeatExchanger1System_setSetPoint_fSetPointAlgorithm"] == pytest.approx(44.0)
    assert production["HNHT_HNLT_HeatExchanger1System_setSetPoint_fSetPointAlgorithm"] == pytest.approx(38.0)
