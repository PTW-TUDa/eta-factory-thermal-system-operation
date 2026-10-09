"""Offline diagnostic reconstruction, without an FMU or a running controller."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.bid_to_action_audit import (
    NETWORK_ROOT,
    changed,
    component_comparisons,
    empty_slot,
    reconstruct_allocations,
    requested_action,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    BASELINE_MBC_ACTIONS,
    MBCComponentActionAdapter,
)


@pytest.fixture
def coupled_config():
    return json.loads((NETWORK_ROOT / "controller/eta_heating_networks_mbc_agents.json").read_text())


@pytest.mark.parametrize(
    "name",
    [
        "CHP1System",
        "CHP2System",
        "CondensingBoilerSystem",
        "VSIStorageSystem",
        "HVFAStorageSystem",
        "HeatPump1System",
        "HeatExchanger1System",
    ],
)
def test_positive_quantity_scaling_preserves_adapted_action(coupled_config, name):
    agent = next(a for a in coupled_config["agents"] if a["name"] == name)
    markets = agent["config"]["base_config"]["connections_markets"]
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    observation = dict.fromkeys(agent["config"]["base_config"]["env_inputs"].values(), 40.0)
    if name == "HeatPump1System":
        observation[agent["config"]["base_config"]["env_inputs"]["fReturnTemperature_hot"]] = 60.0
    commands = []
    powers = []
    for factor in (0.5, 0.75, 1.0, 1.25, 1.5):
        slot = empty_slot(markets)
        slot["cleared_energy_pos"] = 2.0 * factor
        for market in markets:
            slot[f"900_{market}"] = 2.0 * factor
        action = requested_action(agent, coupled_config["environment_specific"], slot, observation)
        commands.append(adapter.adapt(action, observation))
        powers.append(action.get(agent["config"]["base_config"]["env_outputs"].get("fSetPoint")))
    assert all(np.array_equal(command, commands[0]) for command in commands)
    if agent["type"] != "storage":
        assert powers[-1] == pytest.approx(powers[0] * 3)


def test_forward_allocation_reconstruction_preserves_delivery_identity():
    agent = {
        "name": "producer",
        "type": "converter",
        "config": {"base_config": {"connections_markets": ["HNHT"]}},
    }
    config = {"environment_specific": {}, "agents": [agent]}
    rows = [
        {
            "record_type": "clearing",
            "market_id": "HNHT",
            "time": 0,
            "product_type": 3600,
            "lead_time": 3600,
            "clearing_price": 0.1,
            "cleared_sell_producer": 8.0,
            "cleared_buy_producer": 0.0,
            "settlement_start_s": np.nan,
        }
    ]
    rows += [
        {
            "record_type": "terminal_reconstruction",
            "market_id": "HNHT",
            "settlement_start_s": start,
            "settled_sell_producer": 2.0,
            "settled_buy_producer": 0.0,
        }
        for start in range(3600, 7200, 900)
    ]
    ledger = reconstruct_allocations(pd.DataFrame(rows), config)["producer"]
    assert [row["cleared_energy_pos"] for row in ledger[:9]] == [0, 0, 0, 0, 2, 2, 2, 2, 0]


@pytest.mark.parametrize(
    ("component", "request_changed", "category", "location"),
    [
        ("HVFAStorageSystem", False, "D", "local_binary_storage"),
        ("HeatPump1System", False, "C", "local_quantity_bottleneck"),
        ("CondensingBoilerSystem", True, "D", "fixed_temperature_adapter"),
    ],
)
def test_collapse_categories_distinguish_binary_mapping_and_bottleneck(component, request_changed, category, location):
    base = {
        "component": component,
        "time_s": 0,
        "period": 0,
        "allocation_HNHT_kwh": 1.0,
        "allocation_HNLT_kwh": 0.0,
        "allocated_buy_kwh": 0.0,
        "allocated_sell_kwh": 1.0,
        "requested_on": 1,
        "requested_power_kw": 4.0,
        "requested_loading": np.nan,
        "written_on": 1,
        "written_setpoint": 59.0,
        "written_loading": np.nan,
    }
    other = base | {"allocation_HNHT_kwh": 2.0, "allocated_sell_kwh": 2.0}
    if request_changed:
        other["requested_power_kw"] = 8.0
    output = component_comparisons(
        {"B0": pd.DataFrame([base]), "F2": pd.DataFrame([other]), "F3": pd.DataFrame([base])}
    )
    ridge = output[output.variant == "F2"].iloc[0]
    assert ridge.first_stage == category
    assert ridge.collapse_location == location
    assert not ridge.written_changed


def test_unobserved_selector_is_not_a_false_difference():
    assert not changed([1.0, np.nan], [1.0, np.nan])
    assert changed([1.0, np.nan], [0.0, np.nan])
