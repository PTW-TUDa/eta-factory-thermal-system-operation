from __future__ import annotations

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.consumer import ConsumerAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.converter import ConverterAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.market import MarketAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.storage import StorageAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.system_operator import (
    SystemOperatorAgent,
)
from eta_factory_thermal_system_operation.tests.helpers import make_observation

AGENT_CLASSES = {
    "market": MarketAgent,
    "converter": ConverterAgent,
    "storage": StorageAgent,
    "consumer": ConsumerAgent,
    "system_operator": SystemOperatorAgent,
}


def _build_agents(agents_config):
    exp = agents_config["environment_specific"]
    markets = {}
    traders = {}
    for agent_def in agents_config["agents"]:
        cls = AGENT_CLASSES[agent_def["type"]]
        obj = cls(agent_def["name"], agent_def["type"], agent_def["config"], exp)
        if agent_def["type"] == "market":
            markets[agent_def["name"]] = obj
        else:
            traders[agent_def["name"]] = obj
        obj.setup_agent()
    return markets, traders, exp


def test_full_mbc_loop_executes(agents_config):
    markets, traders, exp = _build_agents(agents_config)
    products = dict(zip(exp["products"][0], exp["products"][1], strict=False))
    obs = make_observation(time=0, heat_energy=0.0)
    for name in [
        "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate",
        "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate",
        "HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate",
        "fHeatEnergy_StaticHeating",
        "fHeatEnergy_CentralMachineHeating",
        "fHeatEnergy_HeatExchanger1",
        "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",
        "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",
    ]:
        obs.setdefault(name, 65.0 if "Temperature" in name else 0.0)
    for trader in traders.values():
        trader.get_state(obs, 0)
    for product in sorted(products.keys(), reverse=True):
        for lead_time in sorted(products[product], reverse=True):
            for trader in traders.values():
                for msg in trader.trade({"product_type": product, "lead_time": lead_time}):
                    markets[msg["reciever_id"]].process_msg(msg)
            for market in markets.values():
                for msg in market.clear({"product_type": product, "lead_time": lead_time}, 0.0):
                    traders[msg["reciever_id"]].process_msg(msg)
    for trader in traders.values():
        if trader.return_agent_type() == "system_operator":
            for msg in trader.return_balancing_energy_price():
                traders[msg["reciever_id"]].process_msg(msg)
    for trader in traders.values():
        action = trader.set_actions()
        assert isinstance(action, dict)


def test_architecture_contains_expected_traders(agents_config):
    _, traders, _ = _build_agents(agents_config)
    expected = {
        "BufferStorage_HNHT",
        "VSIStorageSystem",
        "CHP1System",
        "CHP2System",
        "CondensingBoilerSystem",
        "StaticHeatingSystem",
        "CentralMachineHeatingSystem",
        "HeatExchanger1System",
    }
    assert set(traders.keys()) == expected


def test_two_agent_mbc_consumer_buys_converter_sells_clearing(agents_config, tmp_path):
    """
    Full integration: one consumer and one converter plus market.
    Asserts MBC architecture: consumer with positive demand submits buy order,
    converter submits sell order, market clears and both receive trade_msg.
    """
    exp = {**agents_config["environment_specific"], "scenario_data_dir": str(tmp_path)}
    markets, traders, _ = _build_agents({**agents_config, "environment_specific": exp})
    product = {"product_type": 900, "lead_time": 0}
    market = next(iter(markets.values()))

    obs0 = make_observation(time=0, scenario_time=0)
    obs0["fHeatEnergy_StaticHeating"] = 100.0
    obs0["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate"] = 0.0
    obs0["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"] = 65.0
    obs0["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"] = 55.0
    for k in (
        "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate",
        "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate",
        "fHeatEnergy_CentralMachineHeating",
        "fHeatEnergy_HeatExchanger1",
    ):
        obs0.setdefault(k, 0.0)
    for t in traders.values():
        t.get_state(obs0, 0)

    obs1 = make_observation(time=30, scenario_time=30)
    obs1["fHeatEnergy_StaticHeating"] = 150.0
    obs1["HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate"] = 0.0
    obs1["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"] = 65.0
    obs1["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"] = 55.0
    for k in (
        "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate",
        "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate",
        "fHeatEnergy_CentralMachineHeating",
        "fHeatEnergy_HeatExchanger1",
    ):
        obs1.setdefault(k, 0.0)
    for t in traders.values():
        t.get_state(obs1, 1)

    orders = []
    for t in traders.values():
        for msg in t.trade(product):
            market.process_msg(msg)
            orders.append(msg)

    buy_orders = [m for m in orders if m["order_type"] == "buy"]
    sell_orders = [m for m in orders if m["order_type"] == "sell"]
    assert any(m["sender_id"] == "StaticHeatingSystem" for m in buy_orders), (
        "Consumer with positive demand must submit a buy order"
    )
    assert any(m["sender_id"] == "CondensingBoilerSystem" for m in sell_orders), (
        "Converter must submit a sell order for 15-min product"
    )

    trades = market.clear(product, 0.0)
    if buy_orders and sell_orders:
        assert len(trades) > 0, "Market must clear when buy and sell overlap"
    buy_trades = [m for m in trades if m["trade_type"] == "buy"]
    sell_trades = [m for m in trades if m["trade_type"] == "sell"]
    for msg in buy_trades:
        traders[msg["reciever_id"]].process_msg(msg)
    for msg in sell_trades:
        traders[msg["reciever_id"]].process_msg(msg)

    if len(trades) > 0:
        assert any(m["trade_type"] == "buy" for m in trades), "Clearing must produce buy trade messages"
        assert any(m["trade_type"] == "sell" for m in trades), "Clearing must produce sell trade messages"


def test_di3_falls_back_to_di1_and_runs_through_hnht_bidding_and_clearing(agents_config, tmp_path):
    timestamps = pd.date_range("2025-01-01", periods=196, freq="60s")
    scenario = pd.DataFrame(
        {
            "Time (UTC)": timestamps,
            "static_heating_thermal_load": -12.0,
            "central_machine_heating_thermal_load": 0.0,
            "hex1_thermal_load": 0.0,
            "t_amb": 5.0,
            "electricity_price_euro_per_kWh": 0.2,
            "gas_price_euro_per_kWh": 0.08,
            "feed_in_tariff_euro_per_kWh": 0.07,
        }
    )
    scenario.to_csv(tmp_path / "ETAFactory_HNHT_ScenarioData.csv", sep=";", decimal=",", index=False)
    static_config = next(agent for agent in agents_config["agents"] if agent["name"] == "StaticHeatingSystem")
    static_config["config"]["model_config"]["model_parameters"]["forecast_provider"] = "ridge_regression"
    exp = {**agents_config["environment_specific"], "scenario_data_dir": str(tmp_path)}
    markets, traders, _ = _build_agents({**agents_config, "environment_specific": exp})
    static_heating = traders["StaticHeatingSystem"]
    assert static_heating.demand_forecast_provider.provider_id == ("ridge_regression-with-persistence-fallback")

    obs = make_observation(time=900, scenario_time=900, upper_temp=66.0, lower_temp=66.0)
    for name in (
        "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate",
        "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate",
        "HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate",
        "fHeatEnergy_StaticHeating",
        "fHeatEnergy_CentralMachineHeating",
        "fHeatEnergy_HeatExchanger1",
    ):
        obs[name] = 0.0
    obs["HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"] = 65.0
    obs["HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"] = 55.0
    for trader in traders.values():
        trader.get_state(obs, 0)

    product = {"product_type": 900, "lead_time": 0}
    market = markets["HNHT"]
    orders = []
    for trader in traders.values():
        for msg in trader.trade(product):
            orders.append(msg)
            market.process_msg(msg)

    static_orders = [msg for msg in orders if msg["sender_id"] == "StaticHeatingSystem"]
    assert len(static_orders) == 1
    assert static_orders[0]["order_type"] == "buy"
    assert static_orders[0]["quantity"] == 3.0
    forecast = static_heating.latest_forecasts[(900, 0)]
    assert forecast["forecast_status"] == "fallback"
    assert forecast["forecast_fallback_from"] == "ridge_regression"
    assert static_heating.forecast_diagnostics(product)["actual_target_kw"] == -12.0

    trades = market.clear(product, 900.0)
    assert any(msg["reciever_id"] == "StaticHeatingSystem" and msg["trade_type"] == "buy" for msg in trades)


def test_hnht_scenario_consumers_declare_negative_consumption_sign(agents_config):
    consumers = [agent for agent in agents_config["agents"] if agent["type"] == "consumer"]

    assert consumers
    assert all(
        agent["config"]["model_config"]["model_parameters"]["forecast_sign_convention"] == "negative_for_consumption"
        for agent in consumers
    )
