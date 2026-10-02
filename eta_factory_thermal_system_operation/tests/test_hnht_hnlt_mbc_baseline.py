from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from eta_factory_thermal_system_operation.utils.mbc_utils.components.consumer import (
    ConsumerAgent,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.components.market import MarketAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.storage import StorageAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting import DemandSignConvention
from eta_factory_thermal_system_operation.utils.mbc_utils.models.pricing_models import (
    cool_producer_pricing,
    demand_pricing,
    thermal_network_pricing,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.models.quantity_models import (
    cooling_utility,
    demand_prescribed,
    thermal_network,
)

CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "eta_heating_networks" / "controller" / "eta_heating_networks_mbc_agents.json"
)
HNHT_ONLY_CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "eta_hnht_only" / "controller" / "eta_hnht_only_mbc_agents.json"
)


@pytest.fixture(scope="module")
def mbc_config() -> dict[str, object]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_hnht_and_hnlt_markets_are_independent_instances(mbc_config: dict[str, object]) -> None:
    definitions = [agent for agent in mbc_config["agents"] if agent["type"] == "market"]
    markets = {
        definition["name"]: MarketAgent(
            definition["name"],
            definition["type"],
            definition["config"],
            mbc_config["environment_specific"],
        )
        for definition in definitions
    }
    for market in markets.values():
        market.setup_agent()

    assert set(markets) == {"HNHT", "HNLT"}
    assert markets["HNHT"] is not markets["HNLT"]
    assert markets["HNHT"].order_books is not markets["HNLT"].order_books


def test_every_baseline_agent_has_exactly_one_expected_market(mbc_config: dict[str, object]) -> None:
    assignments = {
        agent["name"]: agent["config"]["base_config"]["connections_markets"]
        for agent in mbc_config["agents"]
        if agent["type"] != "market"
    }
    assert assignments == {
        "BufferStorage_HNHT": ["HNHT"],
        "BufferStorage_HNLT": ["HNLT"],
        "VSIStorageSystem": ["HNHT"],
        "HVFAStorageSystem": ["HNLT"],
        "CHP1System": ["HNHT"],
        "CHP2System": ["HNHT"],
        "CondensingBoilerSystem": ["HNHT"],
        "OuterCapillaryTubeMatsSystem": ["HNLT"],
        "StaticHeatingSystem": ["HNHT"],
        "CentralMachineHeatingSystem": ["HNHT"],
        "CentralMachineSupplySystem": ["HNLT"],
        "CompressorSystem": ["HNLT"],
        "UnderfloorHeatingSystem": ["HNLT"],
        "InnerCapillaryTubeMatsSystem": ["HNLT"],
        "HeatExchanger1System": ["HNHT", "HNLT"],
        "HeatPump1System": ["HNHT", "HNLT"],
    }


def test_heating_converters_use_multinetwork_electricity_observation(mbc_config: dict[str, object]) -> None:
    converters = {agent["name"]: agent for agent in mbc_config["agents"] if agent["type"] == "converter"}
    heating_converters = {
        name: definition
        for name, definition in converters.items()
        if definition["config"]["model_config"]["capacity_model"] == "heating_utility"
    }

    assert set(heating_converters) == {"CHP1System", "CHP2System", "CondensingBoilerSystem"}
    for definition in heating_converters.values():
        assert definition["config"]["base_config"]["env_inputs"]["fElectricPower"] == (
            "eta_without_hnht_hnlt_electric_power"
        )
    assert "fElectricPower" not in converters["OuterCapillaryTubeMatsSystem"]["config"]["base_config"]["env_inputs"]


def test_hnht_only_heating_converter_electricity_observations_are_unchanged() -> None:
    config = json.loads(HNHT_ONLY_CONFIG_PATH.read_text(encoding="utf-8"))
    converters = [agent for agent in config["agents"] if agent["type"] == "converter"]

    assert {agent["name"] for agent in converters} == {"CHP1System", "CHP2System", "CondensingBoilerSystem"}
    for definition in converters:
        assert definition["config"]["base_config"]["env_inputs"]["fElectricPower"] == (
            "eta_without_hnht_electric_power"
        )


def test_all_configured_fmu_inputs_are_available_to_agents(mbc_config: dict[str, object]) -> None:
    state_path = CONFIG_PATH.parents[1] / "experiments" / "mbc" / "state_variables.csv"
    with state_path.open(encoding="utf-8", newline="") as state_file:
        state_variables = {row["name"]: row for row in csv.DictReader(state_file, delimiter=";")}

    configured_inputs = {
        state_name
        for agent in mbc_config["agents"]
        for state_name in agent["config"]["base_config"]["env_inputs"].values()
    }
    assert configured_inputs
    assert all(state_variables[name]["is_agent_observation"].lower() == "true" for name in configured_inputs)


def _demand_order(physical_heat_flow_kw: float) -> dict[str, object]:
    market_demand = ConsumerAgent._forecast_to_market_demand(
        physical_heat_flow_kw,
        DemandSignConvention.NEGATIVE_FOR_CONSUMPTION,
    )
    quantities = demand_prescribed(
        {
            "model_inputs": {
                "demand": market_demand,
                "trading_time": 900,
                "product_type": 900,
                "product_allocation": 1.0,
                "cleared_energy_neg": [0.0],
                "cleared_energy_pos": [0.0],
            }
        }
    )
    return demand_pricing(
        {
            "model_parameters": {
                "name": "test",
                "markets": ["HNLT"],
                "min_acceptance_ratio": 0.0,
            },
            "model_inputs": {
                "quantities": quantities,
                "product_type": 900,
                "product_lead_time": 0,
                "positive_market_limit": 0.3,
                "negative_market_limit": -0.3,
            },
        }
    )[0]


@pytest.mark.parametrize("physical_heat_flow_kw", [10.0, 25.0])
def test_positive_hnlt_profiles_create_sell_orders(physical_heat_flow_kw: float) -> None:
    order = _demand_order(physical_heat_flow_kw)
    assert order["order_type"] == "sell"
    assert order["quantity"] > 0


@pytest.mark.parametrize("physical_heat_flow_kw", [-10.0, -25.0])
def test_negative_consumer_profiles_create_buy_orders(physical_heat_flow_kw: float) -> None:
    order = _demand_order(physical_heat_flow_kw)
    assert order["order_type"] == "buy"
    assert order["quantity"] > 0


def test_octm_cooling_converter_bids_for_heat_withdrawal() -> None:
    quantities = cooling_utility(
        {
            "model_parameters": {"nominal_thermal_power": 100.0},
            "model_inputs": {
                "product_type": 900,
                "trading_time": 900,
                "product_allocation": 1.0,
                "cleared_energy_neg": [0.0],
            },
        }
    )
    order = cool_producer_pricing(
        {
            "model_parameters": {
                "name": "OuterCapillaryTubeMatsSystem",
                "markets": ["HNLT"],
                "min_acceptance_ratio": 0.0,
                "willingness_to_pay_ratio": 1.0,
            },
            "model_inputs": {
                "quantities": quantities,
                "product_type": 900,
                "product_lead_time": 0,
                "positive_market_limit": 0.3,
            },
        }
    )[0]

    assert order["order_type"] == "buy"
    assert order["quantity"] == pytest.approx(25.0)


def test_hvfa_buy_loads_and_sell_unloads() -> None:
    storage = object.__new__(StorageAgent)
    storage.agent_config = {
        "base_config": {
            "env_outputs": {
                "bSetStatusOn": "status",
                "bLoading": "loading",
            }
        },
        "model_config": {
            "model_parameters": {
                "orientation_storage_mode": False,
                "is_heat_storage": True,
            }
        },
    }
    storage.trading_table = [{"cleared_energy_pos": 0.0, "cleared_energy_neg": 1.0}]
    assert storage.set_actions() == {"status": 1.0, "loading": 1.0}

    storage.trading_table = [{"cleared_energy_pos": 1.0, "cleared_energy_neg": 0.0}]
    assert storage.set_actions() == {"status": 1.0, "loading": 0.0}


def test_hnlt_system_operator_buys_below_and_sells_above_mode_target() -> None:
    model_parameters = {
        "target_temperature": 43.0,
        "target_temperature_heating": 43.0,
        "target_temperature_production": 37.0,
        "temperature_limits": [25.0, 55.0],
        "heat_capacity": 4180,
        "soc_range": [0.0, 1.0],
        "name": "BufferStorage_HNLT",
        "markets": ["HNLT"],
        "min_acceptance_ratio": 0.0,
    }

    def order_at(temperature: float, production_mode: float) -> dict[str, object]:
        inputs = {
            "fUpperTemperature": temperature,
            "fLowerTemperature": temperature,
            "bProductionModeActivated": production_mode,
            "product_type": 900,
            "product_lead_time": 0,
            "buy_product_allocation": 1.0,
            "sell_product_allocation": 1.0,
            "positive_market_limit": 0.3,
            "negative_market_limit": -0.3,
        }
        quantities = thermal_network({"model_parameters": model_parameters, "model_inputs": inputs})
        return thermal_network_pricing(
            {"model_parameters": model_parameters, "model_inputs": {**inputs, "quantities": quantities}}
        )[0]

    assert order_at(40.0, 0.0)["order_type"] == "buy"
    assert order_at(46.0, 0.0)["order_type"] == "sell"
    assert order_at(35.0, 1.0)["order_type"] == "buy"
    assert order_at(40.0, 1.0)["order_type"] == "sell"


def test_scenario_alias_uses_multinetwork_electricity_name(mbc_config: dict[str, object]) -> None:
    experiment_path = CONFIG_PATH.parents[1] / "experiments" / "mbc" / "config.json"
    experiment = json.loads(experiment_path.read_text(encoding="utf-8"))
    scenario = experiment["settings"]["scenario_files"][0]

    assert scenario["rename_cols"] == {"eta_without_hnht_electric_power": "eta_without_hnht_hnlt_electric_power"}
    assert mbc_config["environment_specific"]["electricity_demand_signal"] == "eta_without_hnht_hnlt_electric_power"
