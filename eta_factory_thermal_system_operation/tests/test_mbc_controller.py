from __future__ import annotations

import math

from eta_factory_thermal_system_operation.eta_hnht_only.controller.mbc_controller import MBCController


def test_resolve_scenario_time_prefers_observation_value():
    observation = {"scenario_time": 3660.0}
    assert MBCController._resolve_scenario_time(observation, fallback_time=30.0) == 3660.0


def test_resolve_scenario_time_falls_back_for_nan():
    observation = {"scenario_time": math.nan}
    assert MBCController._resolve_scenario_time(observation, fallback_time=90.0) == 90.0
