from __future__ import annotations

import json
from pathlib import Path

import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.reward_calculation import RewardCalculator

_CONFIG_DIR = Path(__file__).resolve().parents[1] / "eta_hnht_only" / "config"


def _load_json(name: str) -> dict:
    path = _CONFIG_DIR / name
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.parametrize(
    "config_name",
    ["eta_hnht_only_mas.json", "eta_hnht_only_mas_live.json"],
)
def test_mas_reward_settings_cover_required_keys(config_name: str) -> None:
    data = _load_json(config_name)
    rs = data["environment_specific"]["reward_settings"]
    missing = RewardCalculator.REQUIRED_REWARD_SETTINGS_KEYS - rs.keys()
    assert not missing, f"{config_name} missing reward_settings keys: {missing}"


def test_ppo_config_still_has_optional_runtime_violation_cost_keys() -> None:
    """DRL configs unchanged: they may keep legacy keys for non-zero runtime penalties."""
    data = _load_json("eta_hnht_only_ppo.json")
    rs = data["environment_specific"]["reward_settings"]
    assert "chp1_runtime_violation_costs" in rs
    assert "chp2_runtime_violation_costs" in rs
