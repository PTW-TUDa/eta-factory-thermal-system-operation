from __future__ import annotations

import math
from types import SimpleNamespace

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.controller.mbc_controller import MBCController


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
        pd.Timestamp("2025-02-01 00:03").to_pydatetime()
        - pd.Timestamp("2024-08-10").to_pydatetime()
    ).total_seconds()
    assert controller._source_aligned_scenario_time(900.0) == expected_offset + 900.0


def test_source_aligned_scenario_time_falls_back_without_source_origin():
    controller = object.__new__(MBCController)
    controller._forecast_source_origin = None

    assert controller._source_aligned_scenario_time(900.0) == 900.0
