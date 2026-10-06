"""Characterize the pre-refactor HNHT MBC observation and market behavior.

These tests describe the current implementation, including behavior that may
look surprising. They are the regression baseline for extracting shared MBC
utilities; they are not a specification for the future observation adapter.

Track-1 correctness exceptions: residual fixtures use BUY -> cleared_energy_neg
and SELL -> cleared_energy_pos, and clearing assertions enforce configured MAR.
The observation interpretation and controller configuration remain unchanged.

The later ``eta_heating_networks`` adapter has a separate, authoritative sign
requirement which is not implemented on this branch yet:

* network withdrawals: StaticHeating, CentralMachineHeating,
  UnderfloorHeating, and InnerCapillaryTubeMats -> buy;
* HNLT injections: Compressor and CentralMachineSupply -> sell.

In particular, CentralMachineSupply must be normalized as an HNLT injection.
Generic agents must eventually consume canonical quantities rather than the
FMU- and installation-specific signal names characterized below.
"""

from __future__ import annotations

import inspect

import pytest

from eta_factory_thermal_system_operation.tests.helpers import make_observation
from eta_factory_thermal_system_operation.tests.test_consumer import _make_consumer
from eta_factory_thermal_system_operation.tests.test_converter import _make_converter
from eta_factory_thermal_system_operation.tests.test_market_agent import _make_market
from eta_factory_thermal_system_operation.utils.mbc_utils.components import (
    consumer as consumer_module,
    converter as converter_module,
    trader as trader_module,
)

PRODUCT_15_MIN = {"product_type": 900, "lead_time": 0}
PRODUCT_1_HOUR = {"product_type": 3600, "lead_time": 0}
STATIC_HEATING_KEY = "fHeatEnergy_StaticHeating"
STATIC_HEATING_WMZ = "HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate"
CHP_HEAT_KEY = "HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy"
DEFAULT_ELECTRIC_POWER_KEY = "eta_without_hnht_electric_power"
HNHT_HEAT_FLOW_ALIASES = {
    STATIC_HEATING_KEY: STATIC_HEATING_WMZ,
    "fHeatEnergy_CentralMachineHeating": "HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate",
    "fHeatEnergy_HeatExchanger1": "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate",
}


def _observe_consumer_delta(agent, delta_kwh: float) -> None:
    """Apply the current cumulative-energy interpretation over one 30 s step."""
    agent.get_state(make_observation(time=0, **{STATIC_HEATING_KEY: 100.0}), 0)
    agent.get_state(make_observation(time=30, **{STATIC_HEATING_KEY: 100.0 + delta_kwh}), 1)


def _observe_converter(
    agent,
    *,
    electricity_demand_kw: float = 0.0,
    electric_power_key: str = DEFAULT_ELECTRIC_POWER_KEY,
) -> None:
    agent.get_state(
        make_observation(
            time=0,
            **{
                CHP_HEAT_KEY: 0.0,
                electric_power_key: electricity_demand_kw,
            },
        ),
        0,
    )


def test_heat_flow_mapping_prefers_configured_signal_over_alias(experiment_config):
    agent = _make_consumer(
        experiment_config,
        heat_energy_aliases=[STATIC_HEATING_WMZ],
    )
    agent.get_state(make_observation(time=0, **{STATIC_HEATING_KEY: 100.0, STATIC_HEATING_WMZ: 500.0}), 0)
    agent.get_state(make_observation(time=30, **{STATIC_HEATING_KEY: 98.0, STATIC_HEATING_WMZ: 700.0}), 1)

    assert agent.trading_table[0]["real_energy_pos"] == pytest.approx(2.0)
    assert agent.trading_table[0]["real_energy_neg"] == 0.0


@pytest.mark.parametrize(("energy_key", "alias_key"), HNHT_HEAT_FLOW_ALIASES.items())
@pytest.mark.parametrize("mode", ["sim", "live"])
def test_heat_flow_mapping_uses_configured_alias(experiment_config, mode, energy_key, alias_key):
    experiment_config["mbc_observation_mode"] = mode
    agent = _make_consumer(
        experiment_config,
        heat_energy_key=energy_key,
        heat_energy_aliases=[alias_key],
    )
    agent.get_state(make_observation(time=0, **{alias_key: 20.0}), 0)
    agent.get_state(make_observation(time=30, **{alias_key: 17.5}), 1)

    assert agent.trading_table[0]["real_energy_pos"] == pytest.approx(2.5)


def test_unmapped_heat_flow_key_is_accepted_when_direct_signal_exists(experiment_config):
    agent = _make_consumer(experiment_config, heat_energy_key="custom_heat")
    agent.get_state(make_observation(time=0, **{"custom_heat": -4.0}), 0)

    assert agent.trading_table[0]["real_energy_pos"] == 0.0
    assert agent.trading_table[0]["real_energy_neg"] == 0.0


def test_missing_unmapped_heat_flow_raises_without_fallback(experiment_config):
    agent = _make_consumer(experiment_config, heat_energy_key="custom_heat")

    with pytest.raises(KeyError, match="custom_heat"):
        agent.get_state(make_observation(time=0), 0)


def test_mapped_heat_flow_with_missing_direct_and_alias_signal_raises(experiment_config):
    agent = _make_consumer(experiment_config, heat_energy_aliases=[STATIC_HEATING_WMZ])

    with pytest.raises(KeyError, match=STATIC_HEATING_WMZ):
        agent.get_state(make_observation(time=0), 0)


def test_consumer_get_state_fails_when_observation_lacks_heat_flow(experiment_config):
    agent = _make_consumer(experiment_config)
    with pytest.raises(KeyError, match="fHeatEnergy"):
        agent.get_state(make_observation(time=0), 0)


@pytest.mark.parametrize("module", [consumer_module, converter_module, trader_module])
def test_decoupled_agent_modules_contain_no_hnht_observation_or_absolute_use_case_import(module):
    source = inspect.getsource(module)

    assert "HNHT_" not in source
    assert "eta_without_hnht_electric_power" not in source
    assert ".eta_hnht_only." not in source


def test_unavailable_optional_demand_source_falls_back_to_meter_delta(experiment_config):
    agent = _make_consumer(experiment_config, demand="missing-demand-source.csv")
    _observe_consumer_delta(agent, -1.5)

    order = agent.trade(PRODUCT_15_MIN)[0]

    assert agent.has_demand is False
    assert agent.demands is None
    assert order["order_type"] == "buy"
    assert order["quantity"] == pytest.approx(1.5)


@pytest.mark.parametrize(
    ("delta_kwh", "real_pos_kwh", "real_neg_kwh", "signed_quantity_kwh", "order_type", "price"),
    [
        (-2.0, 2.0, 0.0, 2.0, "buy", 0.3),
        (2.0, 0.0, 2.0, -2.0, "sell", -0.3),
        (0.0, 0.0, 0.0, 0.0, "sell", -0.3),
    ],
)
def test_consumer_meter_delta_to_order_characterization(
    experiment_config,
    delta_kwh,
    real_pos_kwh,
    real_neg_kwh,
    signed_quantity_kwh,
    order_type,
    price,
):
    """The short-product kWh quantity equals the cumulative-meter delta."""
    agent = _make_consumer(experiment_config)
    _observe_consumer_delta(agent, delta_kwh)

    order = agent.trade(PRODUCT_15_MIN)[0]

    assert agent.trading_table[0]["real_energy_pos"] == pytest.approx(real_pos_kwh)
    assert agent.trading_table[0]["real_energy_neg"] == pytest.approx(real_neg_kwh)
    assert agent.min_demand == pytest.approx(signed_quantity_kwh)
    assert order["quantity"] == pytest.approx(abs(signed_quantity_kwh))
    assert order["order_type"] == order_type
    assert order["price"] == price
    assert order["reciever_id"] == "HNHT"


@pytest.mark.parametrize(
    ("delta_kwh", "cleared_field", "expected_type", "expected_quantity_kwh"),
    [
        (-2.0, "cleared_energy_neg", "buy", 1.0),
        (2.0, "cleared_energy_pos", "sell", 1.0),
    ],
)
def test_consumer_order_is_residual_after_previously_cleared_energy(
    experiment_config,
    delta_kwh,
    cleared_field,
    expected_type,
    expected_quantity_kwh,
):
    agent = _make_consumer(experiment_config)
    _observe_consumer_delta(agent, delta_kwh)
    agent.trading_table[0][cleared_field] = 1.0

    order = agent.trade(PRODUCT_15_MIN)[0]

    assert order["order_type"] == expected_type
    assert order["quantity"] == pytest.approx(expected_quantity_kwh)


@pytest.mark.parametrize(
    ("electricity_demand_kw", "expected_price"),
    [
        (0.0, (22.2 * 0.08 + 0.4 + 0.22) / 12.691),
        (10.0, 0.3),
    ],
)
def test_converter_electricity_signal_to_quantity_price_and_order(
    experiment_config,
    electricity_demand_kw,
    expected_price,
):
    """Electricity demand is read directly in kW; product quantities are kWh."""
    agent = _make_converter(experiment_config)
    _observe_converter(agent, electricity_demand_kw=electricity_demand_kw)

    order = agent.trade(PRODUCT_1_HOUR)[0]

    assert order["quantity"] == pytest.approx(12.691)
    assert order["price"] == pytest.approx(expected_price)
    assert order["order_type"] == "sell"
    assert order["reciever_id"] == "HNHT"


def test_converter_uses_freely_configured_electric_power_key(experiment_config):
    electric_power_key = "site_electric_power"
    agent = _make_converter(experiment_config, electric_power_key=electric_power_key)
    _observe_converter(
        agent,
        electricity_demand_kw=10.0,
        electric_power_key=electric_power_key,
    )

    order = agent.trade(PRODUCT_1_HOUR)[0]

    assert order["quantity"] == pytest.approx(12.691)
    assert order["price"] == 0.3
    assert order["order_type"] == "sell"


def test_converter_missing_freely_configured_electric_power_key_raises(experiment_config):
    electric_power_key = "site_electric_power"
    agent = _make_converter(experiment_config, electric_power_key=electric_power_key)
    agent.get_state(make_observation(time=0, **{CHP_HEAT_KEY: 0.0}), 0)

    with pytest.raises(KeyError, match=electric_power_key):
        agent.trade(PRODUCT_1_HOUR)


def test_converter_trade_requires_direct_electricity_demand_observation(experiment_config):
    agent = _make_converter(experiment_config)
    observation = make_observation(time=0, **{CHP_HEAT_KEY: 0.0})
    del observation["eta_without_hnht_electric_power"]
    agent.get_state(observation, 0)

    with pytest.raises(KeyError, match="eta_without_hnht_electric_power"):
        agent.trade(PRODUCT_1_HOUR)


def test_converter_get_state_requires_configured_thermal_signal(experiment_config):
    agent = _make_converter(experiment_config)
    observation = make_observation(time=0)

    with pytest.raises(KeyError, match=CHP_HEAT_KEY):
        agent.get_state(observation, 0)


@pytest.mark.parametrize(
    ("meter_delta", "expected_buy_quantity", "expected_cleared_quantity"),
    [(-1.0, 4.0, 0.0), (-3.25, 13.0, 12.691)],
)
def test_observation_to_orders_to_uniform_market_result(
    experiment_config, meter_delta, expected_buy_quantity, expected_cleared_quantity
):
    """Deterministic no-FMU regression across agents, pricing, and clearing."""
    consumer = _make_consumer(experiment_config)
    converter = _make_converter(experiment_config)
    market = _make_market(experiment_config)

    consumer.get_state(make_observation(time=0, **{STATIC_HEATING_KEY: 100.0}), 0)
    consumer.get_state(make_observation(time=30, **{STATIC_HEATING_KEY: 100.0 + meter_delta}), 1)
    _observe_converter(converter)

    buy_order = consumer.trade(PRODUCT_1_HOUR)[0]
    sell_order = converter.trade(PRODUCT_1_HOUR)[0]
    market.process_msg(buy_order)
    market.process_msg(sell_order)
    trades = market.clear(PRODUCT_1_HOUR, experiment_time=30.0)

    expected_sell_price = (22.2 * 0.08 + 0.4 + 0.22) / 12.691
    expected_clearing_price = (0.3 + expected_sell_price) / 2 if expected_cleared_quantity else None
    assert buy_order["order_type"] == "buy"
    assert buy_order["quantity"] == pytest.approx(expected_buy_quantity)
    assert buy_order["price"] == 0.3
    assert sell_order["order_type"] == "sell"
    assert sell_order["quantity"] == pytest.approx(12.691)
    assert sell_order["price"] == pytest.approx(expected_sell_price)
    assert sell_order["min_acceptance_ratio"] == 1.0
    if expected_cleared_quantity:
        assert len(trades) == 2
        assert {trade["trade_type"] for trade in trades} == {"buy", "sell"}
        assert all(trade["quantity"] == pytest.approx(expected_cleared_quantity) for trade in trades)
        assert all(trade["price"] == pytest.approx(expected_clearing_price) for trade in trades)
    else:
        assert trades == []

    result = market.trading_table_longtime[-1]
    assert result["total_buy_qty"] == pytest.approx(expected_buy_quantity)
    assert result["total_sell_qty"] == pytest.approx(12.691)
    assert result["total_cleared_qty"] == pytest.approx(expected_cleared_quantity)
    if expected_clearing_price is None:
        assert result["clearing_price"] is None
    else:
        assert result["clearing_price"] == pytest.approx(expected_clearing_price)


def test_zero_quantity_consumer_order_is_suppressed_by_market(experiment_config):
    consumer = _make_consumer(experiment_config)
    market = _make_market(experiment_config)
    _observe_consumer_delta(consumer, 0.0)

    zero_order = consumer.trade(PRODUCT_15_MIN)[0]
    market.process_msg(zero_order)

    assert zero_order["order_type"] == "sell"
    assert zero_order["quantity"] == 0.0
    assert market.order_books[900][0] == []
