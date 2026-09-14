from __future__ import annotations

import math
from types import SimpleNamespace

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.controller.mbc_controller import MBCController
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.consumer import (
    ConsumerAgent,
)


def test_resolve_scenario_time_prefers_observation_value():
    observation = {"scenario_time": 3660.0}
    assert MBCController._resolve_scenario_time(observation, fallback_time=30.0) == 3660.0


def test_resolve_scenario_time_falls_back_for_nan():
    observation = {"scenario_time": math.nan}
    assert MBCController._resolve_scenario_time(observation, fallback_time=90.0) == 90.0


def test_source_aligned_scenario_time_uses_episode_slice_and_random_offset():
    controller = object.__new__(MBCController)
    controller._forecast_source_origin = pd.Timestamp("2024-08-10").to_pydatetime()
    manager = SimpleNamespace(
        scenarios=pd.DataFrame(
            {"load": [0.0, 0.0, 0.0]},
            index=pd.date_range("2025-02-01", periods=3, freq="180s"),
        )
    )
    environment = SimpleNamespace(scenario_manager=manager, _scenario_offset=1)
    controller.env = SimpleNamespace(envs=[environment])

    expected_offset = (
        pd.Timestamp("2025-02-01 00:03").to_pydatetime() - pd.Timestamp("2024-08-10").to_pydatetime()
    ).total_seconds()
    assert controller._source_aligned_scenario_time(900.0) == expected_offset + 900.0


def test_source_aligned_scenario_time_falls_back_without_source_origin():
    controller = object.__new__(MBCController)
    controller._forecast_source_origin = None

    assert controller._source_aligned_scenario_time(900.0) == 900.0


def test_market_clearing_order_is_explicit_and_reversible():
    controller = object.__new__(MBCController)
    products = {900: [0], 3600: [0, 3600, 7200]}

    controller.clearing_order = "forward_first"
    assert controller._ordered_product_types(products) == [3600, 900]
    assert controller._ordered_lead_times(products[3600]) == [7200, 3600, 0]

    controller.clearing_order = "near_term_first"
    assert controller._ordered_product_types(products) == [900, 3600]
    assert controller._ordered_lead_times(products[3600]) == [0, 3600, 7200]


def test_decision_log_enrichment_keeps_forecast_and_interval_balancing_distinct():
    controller = object.__new__(MBCController)
    consumer = object.__new__(ConsumerAgent)
    consumer.latest_forecasts = {
        (900, 0): {
            "forecast_point_kw": -4.0,
            "forecast_target_start_s": 100.0,
            "forecast_target_end_s": 1000.0,
        }
    }
    consumer.forecast_data_source = None
    consumer.trading_table_longtime = [{"balancing_energy_HNHT": 0.5, "cost_balancing_energy_HNHT": 0.3}]
    controller.traders = {"StaticHeatingSystem": consumer}
    entry = {"product_type": 900, "lead_time": 0}

    controller._enrich_decision_log_entry(entry)

    forecast = entry["forecast_diagnostics"]["StaticHeatingSystem"]
    balancing = entry["interval_balancing"]["StaticHeatingSystem"]
    assert forecast["forecast_point_kw"] == -4.0
    assert forecast["actual_target_kw"] == ""
    assert balancing == {"energy": 0.5, "price": 0.3}
