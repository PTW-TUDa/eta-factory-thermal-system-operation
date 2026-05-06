from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest


@pytest.fixture
def experiment_config() -> dict[str, Any]:
    """Minimal experiment config matching the JSON agents file."""
    data_dir = pathlib.Path(__file__).parents[1] / "eta_hnht_only" / "data"
    return {
        "products": [[900, 3600], [[0], [0, 3600, 7200]]],
        "sampling_time": 30,
        "positive_market_limit": 0.3,
        "negative_market_limit": -0.3,
        "is_power_controlled": False,
        "scenario_data_dir": str(data_dir.resolve()),
        "mas_observation_mode": "sim",
    }


@pytest.fixture
def agents_config() -> dict[str, Any]:
    """Load the full JSON agents config."""
    path = pathlib.Path(__file__).parents[1] / "eta_hnht_only" / "controller" / "eta_hnht_only_mas_agents.json"
    with path.open() as f:
        cfg = json.load(f)
    data_dir = pathlib.Path(__file__).parents[1] / "eta_hnht_only" / "data"
    cfg["environment_specific"] = {
        **cfg["environment_specific"],
        "scenario_data_dir": str(data_dir.resolve()),
        "mas_observation_mode": "sim",
    }
    return cfg
